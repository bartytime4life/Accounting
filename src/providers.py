"""How to read each accounting system. Everything here only reads.

Each entry says where people approve access and how to turn that system's answers into a
snapshot (see importing.py). Sources are listed in docs/connections.md.
"""
import re
from datetime import date
from urllib.parse import quote, urlencode, urlsplit

if __package__:
    from .importing import cents, kind_of, role_of
else:
    from importing import cents, kind_of, role_of

PAGES = 200


def rows(value):
    return value if isinstance(value, list) else []


def account(code, name, kind, value, role=None):
    return dict(code=code or "", name=name or "", kind=kind, role=role or role_of(name or "", kind), cents=value)


def document(kind, number, party, issued, due, value, currency="USD"):
    issued = str(issued or "")[:10]
    return dict(kind=kind, number=number or "", party=party or "", issued=issued, due=str(due or "")[:10] or None,
                cents=cents(value), currency=currency or "USD")


def contact(kind, name, email="", phone=""):
    return dict(kind=kind, name=name or "", email=email or "", phone=phone or "")


def usd(currency):
    if currency and str(currency).upper() not in ("USD", "US DOLLAR", "US DOLLARS", "US DOLLAR (USD)"):
        raise ValueError(f"That company keeps its books in {str(currency)[:20]}. Ledger supports US dollars only for now.")


def last_year_end(day):
    return f"{int(day[:4]) - 1}-12-31"


def this_year(now, before):
    """Split balances that count income and expenses since the business began.

    Earlier years' profit moves to equity, so only this year's stays in income and expenses.
    """
    earlier, result = 0, []
    for ref, a in now.items():
        if a["kind"] in ("Revenue", "Expense"):
            old = before.get(ref, 0)
            earlier += old
            a = dict(a, cents=a["cents"] - old)
        result.append(a)
    if earlier:
        result.append(account("", "Retained earnings from earlier years", "Equity", earlier))
    return result


# QuickBooks Online

def quickbooks(api, org, day):
    base = f"https://{'sandbox-' if api.sandbox else ''}quickbooks.api.intuit.com/v3/company/{quote(org, safe='')}/"

    def query(entity, where=""):
        found = []
        for page in range(PAGES):
            text = f"select * from {entity}{where} startposition {page * 1000 + 1} maxresults 1000"
            batch = rows(api.get(base + "query", query=text, minorversion=75).get("QueryResponse", {}).get(entity))
            found += batch
            if len(batch) < 1000:
                return found
        raise api.too_much()

    report = api.get(base + "reports/TrialBalance", start_date=day[:4] + "-01-01", end_date=day,
                     accounting_method="Accrual", minorversion=75)
    usd(report.get("Header", {}).get("Currency"))
    known = {a["Id"]: a for a in query("Account")}
    kinds = {"Asset": "Asset", "Liability": "Liability", "Equity": "Equity", "Revenue": "Revenue", "Expense": "Expense"}
    roles = {"Accounts Receivable": "receivable", "Accounts Payable": "payable", "Bank": "cash"}
    accounts = []
    for row in rows(report.get("Rows", {}).get("Row")):
        data = row.get("ColData")
        if not data or row.get("type") == "Section" or len(data) < 3:
            continue
        info = known.get(data[0].get("id"), {})
        kind = kinds.get(info.get("Classification"))
        name = info.get("FullyQualifiedName") or data[0]["value"]
        accounts.append(account(info.get("AcctNum"), name.replace(":", " · "), kind,
                                cents(data[1].get("value")) - cents(data[2].get("value")), roles.get(info.get("AccountType"))))
    people, documents = [], []
    for entity, kind in (("Customer", "customer"), ("Vendor", "vendor")):
        people += [contact(kind, c.get("DisplayName"), (c.get("PrimaryEmailAddr") or {}).get("Address"),
                           (c.get("PrimaryPhone") or {}).get("FreeFormNumber")) for c in query(entity)]
    for entity, kind, party in (("Invoice", "invoice", "CustomerRef"), ("Bill", "bill", "VendorRef")):
        documents += [document(kind, d.get("DocNumber"), (d.get(party) or {}).get("name"), d.get("TxnDate"), d.get("DueDate"),
                               d.get("Balance"), (d.get("CurrencyRef") or {}).get("value"))
                      for d in query(entity, " where Balance > '0'")]
    return accounts, people, documents, []


# Xero

def xero_orgs(api):
    return [(c["tenantId"], c.get("tenantName"), c["id"]) for c in rows(api.get("https://api.xero.com/connections"))
            if c.get("tenantType") == "ORGANISATION"]


def xero(api, org, day):
    base = "https://api.xero.com/api.xro/2.0/"
    api.headers["Xero-Tenant-Id"] = org

    def pages(path, **more):
        found = []
        for page in range(1, PAGES + 1):
            batch = rows(api.get(base + path, page=page, pageSize=100, **more).get(path))
            found += batch
            if len(batch) < 100:
                return found
        raise api.too_much()

    usd(rows(api.get(base + "Organisation").get("Organisations"))[0].get("BaseCurrency"))
    known = {a["AccountID"]: a for a in rows(api.get(base + "Accounts").get("Accounts"))}
    accounts = []
    for section in rows(api.get(base + "Reports/TrialBalance", date=day)["Reports"][0].get("Rows")):
        for row in rows(section.get("Rows")):
            data = row.get("Cells") or []
            ref = next((x["Value"] for x in rows((data or [{}])[0].get("Attributes")) if x.get("Id") == "account"), None)
            if row.get("RowType") != "Row" or not ref or len(data) < 5:
                continue
            info = known.get(ref, {})
            role = {"DEBTORS": "receivable", "CREDITORS": "payable"}.get(info.get("SystemAccount")) or ("cash" if info.get("Type") == "BANK" else None)
            name = info.get("Name") or re.sub(r"\s*\([^()]*\)$", "", data[0]["Value"])
            # The last two columns are year to date. The two before them cover only the month.
            accounts.append(account(info.get("Code"), name, {"ASSET": "Asset", "LIABILITY": "Liability", "EQUITY": "Equity", "REVENUE": "Revenue",
                                    "EXPENSE": "Expense"}.get(info.get("Class")), cents(data[3].get("Value")) - cents(data[4].get("Value")), role))
    people = []
    for c in pages("Contacts"):
        phone = next((" ".join(filter(None, (p.get("PhoneCountryCode"), p.get("PhoneAreaCode"), p.get("PhoneNumber"))))
                      for p in rows(c.get("Phones")) if p.get("PhoneNumber")), "")
        for flag, kind in (("IsCustomer", "customer"), ("IsSupplier", "vendor")):
            if c.get(flag):
                people.append(contact(kind, c.get("Name"), c.get("EmailAddress"), phone))
    documents = [document("invoice" if d.get("Type") == "ACCREC" else "bill", d.get("InvoiceNumber") or d.get("Reference"),
                          (d.get("Contact") or {}).get("Name"), d.get("DateString"), d.get("DueDateString"), d.get("AmountDue"), d.get("CurrencyCode"))
                 for d in pages("Invoices", Statuses="AUTHORISED")]
    return accounts, people, documents, []


# FreshBooks

def freshbooks_orgs(api):
    me = api.get("https://api.freshbooks.com/auth/api/v1/users/me").get("response", {})
    found = []
    for item in rows(me.get("business_memberships")):
        business = item.get("business") or {}
        uuid = business.get("business_uuid") or item.get("business_uuid")
        if business.get("account_id") and uuid:
            found.append((f"{business['account_id']}/{uuid}", business.get("name"), None))
    return found


def freshbooks(api, org, day):
    number, _, uuid = org.partition("/")
    root = "https://api.freshbooks.com/accounting/"

    def balance(until):
        report = api.get(f"{root}businesses/{quote(uuid, safe='')}/reports/trial_balance", use_ledger_entries="true",
                         start_date="2000-01-01", end_date=until)["response"]["result"]["trial_balance"]
        usd(report.get("currency_code"))
        found = {}
        for r in rows(report.get("data")):
            name, sub = r.get("account_name"), r.get("account_sub_name")
            value = cents((r.get("debit") or {}).get("amount")) - cents((r.get("credit") or {}).get("amount"))
            kind = {"asset": "Asset", "liability": "Liability", "equity": "Equity", "income": "Revenue", "revenue": "Revenue",
                    "expense": "Expense"}.get(str(r.get("account_type")).lower())
            role = "cash" if re.search("cash|bank", str(r.get("account_sub_type")), re.I) else None
            ref = r.get("sub_accountid") or f"{name}/{sub}"
            found[ref] = account(r.get("account_sub_number") or r.get("account_number"), f"{name} · {sub}" if sub and sub != name else name, kind, value,
                                 role_of(name or "") or role)
        return found

    def pages(path, name, **more):
        found = []
        for page in range(1, PAGES + 1):
            result = api.get(f"{root}account/{quote(number, safe='')}/{path}", page=page, per_page=100, **more)["response"]["result"]
            found += rows(result.get(name))
            if page >= int(result.get("pages") or 0):
                return found
        raise api.too_much()

    accounts = this_year(balance(day), {ref: a["cents"] for ref, a in balance(last_year_end(day)).items()})
    clients, vendors = pages("users/clients", "clients"), pages("bill_vendors/bill_vendors", "bill_vendors")
    label = lambda c: c.get("organization") or " ".join(filter(None, (c.get("fname"), c.get("lname")))) or c.get("email")
    people = [contact("customer", label(c), c.get("email"), c.get("bus_phone") or c.get("mob_phone")) for c in clients]
    people += [contact("vendor", v.get("vendor_name"), v.get("primary_contact_email"), v.get("phone")) for v in vendors]
    names = {v.get("vendorid"): v.get("vendor_name") for v in vendors}
    owed = lambda d: d.get("outstanding") or {}
    # Status 1 is a draft, which isn't in the balances yet.
    documents = [document("invoice", d.get("invoice_number"), d.get("current_organization") or d.get("organization") or
                          " ".join(filter(None, (d.get("fname"), d.get("lname")))), d.get("create_date"), d.get("due_date"), owed(d).get("amount"), owed(d).get("code"))
                 for d in pages("invoices/invoices", "invoices") if d.get("status") != 1]
    documents += [document("bill", d.get("bill_number"), names.get(d.get("vendorid")), d.get("issue_date"), d.get("due_date"),
                           owed(d).get("amount"), owed(d).get("code")) for d in pages("bills/bills", "bills")]
    return accounts, people, documents, []


# Wave

WAVE = "https://gql.waveapps.com/graphql/public"


def wave_ask(api, query, **variables):
    answer = api.post(WAVE, dict(query=query, variables=variables))
    if answer.get("errors"):
        raise ValueError("Wave refused the request. The business needs a Wave Pro or Wave Advisor plan to connect.")
    return answer["data"]


def wave_orgs(api):
    data = wave_ask(api, "query { businesses(page: 1, pageSize: 100) { edges { node { id name isArchived } } } }")
    return [(b["node"]["id"], b["node"]["name"], None) for b in data["businesses"]["edges"] if not b["node"].get("isArchived")]


def wave(api, org, day):
    def pages(name, fields, extra=""):
        found, query = [], (f"query ($id: ID!, $page: Int) {{ business(id: $id) {{ currency {{ code }} {name}(page: $page, pageSize: 100{extra}) "
                            f"{{ pageInfo {{ totalPages }} edges {{ node {{ {fields} }} }} }} }} }}")
        for page in range(1, PAGES + 1):
            business = wave_ask(api, query, id=org, page=page)["business"]
            usd(business["currency"]["code"])
            found += [e["node"] for e in business[name]["edges"]]
            if page >= (business[name]["pageInfo"]["totalPages"] or 0):
                return found
        raise api.too_much()

    kinds = {"ASSET": "Asset", "LIABILITY": "Liability", "EQUITY": "Equity", "INCOME": "Revenue", "EXPENSE": "Expense"}
    roles = {"RECEIVABLE": "receivable", "RECEIVABLE_INVOICES": "receivable", "PAYABLE": "payable", "PAYABLE_BILLS": "payable", "CASH_AND_BANK": "cash"}
    accounts = []
    for a in pages("accounts", "name displayId isArchived normalBalanceType type { value } subtype { value } balanceInBusinessCurrency"):
        value = cents(a.get("balanceInBusinessCurrency"))
        if a.get("isArchived") and not value:
            continue
        accounts.append(account(a.get("displayId"), a["name"], kinds.get(a["type"]["value"]),
                                value if a["normalBalanceType"] == "DEBIT" else -value, roles.get(a["subtype"]["value"])))
    people = [contact(kind, c["name"], c.get("email"), c.get("phone")) for field, kind in (("customers", "customer"), ("vendors", "vendor"))
              for c in pages(field, "name email phone")]
    documents = [document("invoice", d.get("invoiceNumber"), (d.get("customer") or {}).get("name"), d.get("invoiceDate"), d.get("dueDate"),
                          d["amountDue"]["value"], d["amountDue"]["currency"]["code"])
                 for d in pages("invoices", "status invoiceNumber invoiceDate dueDate customer { name } amountDue { value currency { code } }")
                 if d.get("status") not in ("DRAFT", "PAID")]
    return accounts, people, documents, [
        "Wave doesn't share unpaid bills with other apps. Add them on the next screen in place of the single extra bill.",
        "Compare income and expenses with Wave's own trial balance. Wave may count earlier years in them."]


# Zoho Books

ZOHO = {"https://accounts.zoho.com": "https://www.zohoapis.com", "https://accounts.zoho.eu": "https://www.zohoapis.eu",
        "https://accounts.zoho.in": "https://www.zohoapis.in", "https://accounts.zoho.com.au": "https://www.zohoapis.com.au",
        "https://accounts.zoho.jp": "https://www.zohoapis.jp", "https://accounts.zohocloud.ca": "https://www.zohoapis.ca",
        "https://accounts.zoho.sa": "https://www.zohoapis.sa"}


def zoho_orgs(api):
    return [(o["organization_id"], o.get("name"), None) for o in rows(api.get(ZOHO[api.home] + "/books/v3/organizations").get("organizations"))]


def zoho(api, org, day):
    base = ZOHO[api.home] + "/books/v3/"

    def pages(path, name=None, **more):
        found = []
        for page in range(1, PAGES + 1):
            answer = api.get(base + path, organization_id=org, page=page, per_page=200, **more)
            found += rows(answer.get(name or path))
            if not (answer.get("page_context") or {}).get("has_more_page"):
                return found
        raise api.too_much()

    mine = next((o for o in rows(api.get(base + "organizations").get("organizations")) if o["organization_id"] == org), {})
    usd(mine.get("currency_code"))
    kinds = {"cash": "Asset", "bank": "Asset", "stock": "Asset", "fixed_asset": "Asset", "intangible_asset": "Asset", "payment_clearing": "Asset",
             "accounts_receivable": "Asset", "accounts_payable": "Liability", "credit_card": "Liability", "equity": "Equity", "income": "Revenue",
             "other_income": "Revenue", "expense": "Expense", "other_expense": "Expense", "cost_of_goods_sold": "Expense"}
    roles = {"accounts_receivable": "receivable", "accounts_payable": "payable", "cash": "cash", "bank": "cash"}
    accounts = []
    for a in pages("chartofaccounts", showbalance="true"):
        group = str(a.get("account_type"))
        kind = kinds.get(group) or ("Asset" if "asset" in group else "Liability" if "liability" in group else kind_of(group))
        value = cents(a.get("current_balance"))
        # Zoho shows a balance as positive on the side that is normal for its type.
        accounts.append(account(a.get("account_code"), a.get("account_name"), kind, value if kind in ("Asset", "Expense") else -value, roles.get(group)))
    people = [contact("vendor" if c.get("contact_type") == "vendor" else "customer", c.get("contact_name"), c.get("email"), c.get("phone"))
              for c in pages("contacts")]
    documents = [document("invoice", d.get("invoice_number"), d.get("customer_name"), d.get("date"), d.get("due_date"), d.get("balance"), d.get("currency_code"))
                 for d in pages("invoices", filter_by="Status.Unpaid")]
    documents += [document("bill", d.get("bill_number"), d.get("vendor_name"), d.get("date"), d.get("due_date"), d.get("balance"), d.get("currency_code"))
                  for d in pages("bills") if d.get("status") not in ("draft", "void", "paid")]
    return accounts, people, documents, ["Compare income and expenses with Zoho's own trial balance. Zoho may count earlier years in them."]


# Sage Accounting

SAGE = "https://api.accounting.sage.com/v3.1/"


def sage_pages(api, path, **more):
    found = []
    for page in range(1, PAGES + 1):
        answer = api.get(SAGE + path, page=page, items_per_page=200, **more)
        found += rows(answer.get("$items"))
        if not answer.get("$next"):
            return found
    raise api.too_much()


def sage_orgs(api):
    return [(b["id"], b.get("displayed_as"), None) for b in sage_pages(api, "businesses")]


def sage(api, org, day):
    api.headers["X-Business"] = org
    usd((api.get(SAGE + "financial_settings").get("base_currency") or {}).get("id"))
    known = {a["id"]: a for a in sage_pages(api, "ledger_accounts", attributes="nominal_code,name,ledger_account_type,ledger_account_group")}
    accounts = []
    for r in rows(api.get(SAGE + "trial_balance", from_date=day[:4] + "-01-01", to_date=day).get("ledger_accounts")):
        info, closing = known.get(r.get("id"), {}), r.get("closing_balance") or {}
        name = info.get("name") or re.sub(r"\s*\(\d+\)\s*$", "", r.get("displayed_as") or "")
        group = " ".join(str((info.get(k) or {}).get("displayed_as") or (info.get(k) or {}).get("id") or "")
                         for k in ("ledger_account_group", "ledger_account_type"))
        accounts.append(account(str(info.get("nominal_code") or ""), name, kind_of(group) or kind_of(name),
                                cents(closing.get("debit")) - cents(closing.get("credit"))))
    people = []
    for c in sage_pages(api, "contacts", attributes="name,email,telephone,contact_types"):
        types = " ".join(str(t.get("id")) for t in rows(c.get("contact_types")))
        people += [contact(kind, c.get("name") or c.get("displayed_as"), c.get("email"), c.get("telephone"))
                   for word, kind in (("CUSTOMER", "customer"), ("VENDOR", "vendor"), ("SUPPLIER", "vendor")) if word in types]
    documents = []
    for path, kind, number in (("sales_invoices", "invoice", "invoice_number"), ("purchase_invoices", "bill", "vendor_reference")):
        documents += [document(kind, d.get(number) or d.get("displayed_as"), (d.get("contact") or {}).get("displayed_as"), d.get("date"), d.get("due_date"),
                               d.get("outstanding_amount"), (d.get("currency") or {}).get("id"))
                      for d in sage_pages(api, path, attributes=f"contact,date,due_date,status,currency,outstanding_amount,{number}")
                      if (d.get("status") or {}).get("id") not in ("DRAFT", "PAID", "VOID")]
    return accounts, people, documents, []


# NetSuite

def netsuite(api, org, day):
    url = f"https://{api.home}.suitetalk.api.netsuite.com/services/rest/query/v1/suiteql"

    def ask(text, *params):
        found = []
        for page in range(PAGES):
            answer = api.post(f"{url}?limit=1000&offset={page * 1000}", dict(q=text, params=list(params)), headers={"Prefer": "transient"})
            found += rows(answer.get("items"))
            if not answer.get("hasMore"):
                return found
        raise api.too_much()

    kinds = {"Bank": "Asset", "AcctRec": "Asset", "UnbilledRec": "Asset", "OthCurrAsset": "Asset", "FixedAsset": "Asset", "OthAsset": "Asset",
             "DeferExpense": "Asset", "AcctPay": "Liability", "CredCard": "Liability", "OthCurrLiab": "Liability", "LongTermLiab": "Liability",
             "DeferRevenue": "Liability", "Equity": "Equity", "Income": "Revenue", "OthIncome": "Revenue", "COGS": "Expense",
             "Expense": "Expense", "OthExpense": "Expense"}

    def balance(until):
        found = {}
        for r in ask("""SELECT a.id, a.acctnumber, a.accountsearchdisplaynamecopy AS name, a.accttype, SUM(l.amount) AS balance
                        FROM transactionaccountingline l JOIN transaction t ON t.id = l.transaction JOIN account a ON a.id = l.account
                        WHERE l.posting = 'T' AND l.accountingbook = 1 AND t.trandate <= TO_DATE(?, 'YYYY-MM-DD')
                        GROUP BY a.id, a.acctnumber, a.accountsearchdisplaynamecopy, a.accttype ORDER BY a.id""", until):
            found[r["id"]] = account(r.get("acctnumber"), r.get("name"), kinds.get(r.get("accttype")), cents(r.get("balance")),
                                     {"AcctRec": "receivable", "AcctPay": "payable", "Bank": "cash"}.get(r.get("accttype")))
        return found

    accounts = this_year(balance(day), {ref: a["cents"] for ref, a in balance(last_year_end(day)).items()})
    people = [contact(kind, c.get("name"), c.get("email"), c.get("phone")) for table, kind in (("customer", "customer"), ("vendor", "vendor"))
              for c in ask(f"SELECT id, COALESCE(companyname, entityid) AS name, email, phone FROM {table} WHERE isinactive = 'F' ORDER BY id")]
    documents = []
    for code, kind in (("CustInvc", "invoice"), ("VendBill", "bill")):
        documents += [document(kind, d.get("number"), d.get("party"), d.get("issued"), d.get("due"), d.get("unpaid"), d.get("currency"))
                      for d in ask("""SELECT t.id, t.tranid AS number, BUILTIN.DF(t.entity) AS party, TO_CHAR(t.trandate, 'YYYY-MM-DD') AS issued,
                                      TO_CHAR(t.duedate, 'YYYY-MM-DD') AS due, t.foreignamountunpaid AS unpaid, c.symbol AS currency
                                      FROM transaction t JOIN currency c ON c.id = t.currency
                                      WHERE t.type = ? AND t.posting = 'T' AND t.foreignamountunpaid > 0 ORDER BY t.id""", code)]
    return accounts, people, documents, ["If this NetSuite account has several subsidiaries or a base currency other than US dollars, don't use these "
                                         "figures. They combine everything in the account."]


# Microsoft Dynamics 365 Business Central

def central(api):
    return f"https://api.businesscentral.dynamics.com/v2.0/{quote(api.home, safe='')}/api/v2.0/companies"


def central_orgs(api):
    return [(c["id"], c.get("displayName") or c.get("name"), None) for c in rows(api.get(central(api)).get("value"))]


def businesscentral(api, org, day):
    base = f"{central(api)}({quote(org, safe='')})/"

    def pages(path, **more):
        found, url = [], base + path + ("?" + urlencode(more, quote_via=quote, safe="$") if more else "")
        for _ in range(PAGES):
            answer = api.get(url)
            found += rows(answer.get("value"))
            url = answer.get("@odata.nextLink")
            if not url:
                return found
            if urlsplit(url)[:2] != ("https", "api.businesscentral.dynamics.com"):
                break
        raise api.too_much()

    usd((pages("companyInformation") or [{}])[0].get("currencyCode"))
    known = {a["number"]: a for a in pages("accounts")}
    kinds = {"Assets": "Asset", "Liabilities": "Liability", "Equity": "Equity", "Income": "Revenue", "Cost of Goods Sold": "Expense", "Expense": "Expense"}
    accounts = []
    for r in pages("trialBalances", **{"$filter": f"dateFilter le {day}"}):
        info = known.get(r.get("number"), {})
        if r.get("accountType", info.get("accountType")) not in (None, "Posting"):
            continue
        category = str(info.get("category", "")).replace("_x0020_", " ")
        sub = str(info.get("subCategory") or "")
        role = role_of(sub) or ("cash" if sub.lower() == "cash" else None)
        accounts.append(account(r.get("number"), r.get("display"), kinds.get(category), cents(r.get("balanceAtDateDebit")) - abs(cents(r.get("balanceAtDateCredit"))), role))
    people = [contact(kind, c.get("displayName"), c.get("email"), c.get("phoneNumber")) for path, kind in (("customers", "customer"), ("vendors", "vendor"))
              for c in pages(path)]
    documents = [document("invoice", d.get("number"), d.get("customerName"), d.get("invoiceDate"), d.get("dueDate"), d.get("remainingAmount"), d.get("currencyCode"))
                 for d in pages("salesInvoices", **{"$filter": "status eq 'Open'"})]
    documents += [document("bill", d.get("vendorInvoiceNumber") or d.get("number"), d.get("vendorName"), d.get("invoiceDate"), d.get("dueDate"),
                           d.get("totalAmountIncludingTax"), d.get("currencyCode")) for d in pages("purchaseInvoices", **{"$filter": "status eq 'Open'"})]
    return accounts, people, documents, ["Business Central doesn't say how much of a bill has been paid. Check any part-paid bill, because it's listed at its full amount."]


# Odoo

def odoo_ask(api, model, method, **body):
    return api.post(f"https://{api.home}/json/2/{model}/{method}", body)


def odoo_orgs(api):
    return [(str(c["id"]), c["name"], None) for c in odoo_ask(api, "res.company", "search_read", domain=[], fields=["name"])]


def odoo(api, org, day):
    company = int(org)

    def everything(model, domain, fields):
        found = []
        for page in range(PAGES):
            batch = rows(odoo_ask(api, model, "search_read", domain=domain, fields=fields, limit=500, offset=page * 500, order="id"))
            found += batch
            if len(batch) < 500:
                return found
        raise api.too_much()

    name = lambda pair: pair[1] if isinstance(pair, list) and len(pair) > 1 else ""
    usd(name(odoo_ask(api, "res.company", "search_read", domain=[["id", "=", company]], fields=["currency_id"])[0]["currency_id"]))
    known = {a["id"]: a for a in everything("account.account", [["company_ids", "in", [company]]], ["code", "name", "account_type"])}

    def balance(until):
        groups = odoo_ask(api, "account.move.line", "formatted_read_group", groupby=["account_id"], aggregates=["balance:sum"],
                          domain=[["parent_state", "=", "posted"], ["date", "<=", until], ["company_id", "=", company]])
        return {g["account_id"][0]: g for g in groups if g.get("account_id")}

    kinds = {"asset": "Asset", "liability": "Liability", "equity": "Equity", "income": "Revenue", "expense": "Expense"}
    roles = {"asset_receivable": "receivable", "liability_payable": "payable", "asset_cash": "cash"}
    now = {}
    for ref, group in balance(day).items():
        info = known.get(ref, {})
        kind = str(info.get("account_type") or "")
        now[ref] = account(info.get("code"), info.get("name") or name(group["account_id"]), kinds.get(kind.split("_")[0]), cents(group["balance:sum"]), roles.get(kind))
    accounts = this_year(now, {ref: cents(g["balance:sum"]) for ref, g in balance(last_year_end(day)).items()})
    people = [contact(kind, c["name"], c.get("email"), c.get("phone")) for rank, kind in (("customer_rank", "customer"), ("supplier_rank", "vendor"))
              for c in everything("res.partner", [[rank, ">", 0]], ["name", "email", "phone"])]
    documents = [document("invoice" if d["move_type"] == "out_invoice" else "bill", (d.get("ref") if d["move_type"] == "in_invoice" else None) or d["name"],
                          name(d.get("partner_id")), d.get("invoice_date"), d.get("invoice_date_due"), d.get("amount_residual"), name(d.get("currency_id")))
                 for d in everything("account.move", [["move_type", "in", ["out_invoice", "in_invoice"]], ["state", "=", "posted"],
                                                      ["amount_residual", ">", 0], ["company_id", "=", company]],
                                     ["move_type", "name", "ref", "partner_id", "invoice_date", "invoice_date_due", "amount_residual", "currency_id"])]
    return accounts, people, documents, []


# ask: what the person types before connecting, as (field, label, hint, pattern)
# token: basic, form or json, for how the system expects the app's own key
PROVIDERS = {
    "quickbooks": dict(name="QuickBooks Online", read=quickbooks, token_style="basic",
                       authorize="https://appcenter.intuit.com/connect/oauth2", token="https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer",
                       scope="com.intuit.quickbooks.accounting", revoke="https://developer.api.intuit.com/v2/oauth2/tokens/revoke",
                       files="Reports → Trial balance, Open invoices and Unpaid bills, then Export"),
    "quickbooks-desktop": dict(name="QuickBooks Desktop", files="Reports → Trial Balance, Open Invoices and Unpaid Bills Detail, then Excel → Create New Worksheet → comma separated (.csv)"),
    "xero": dict(name="Xero", read=xero, orgs=xero_orgs, token_style="basic",
                 authorize="https://login.xero.com/identity/connect/authorize", token="https://identity.xero.com/connect/token",
                 scope="accounting.settings.read accounting.contacts.read accounting.invoices.read accounting.reports.trialbalance.read",
                 files="Reports → Trial Balance, and export awaiting-payment invoices and bills"),
    "freshbooks": dict(name="FreshBooks", read=freshbooks, orgs=freshbooks_orgs, token_style="json",
                       authorize="https://auth.freshbooks.com/oauth/authorize/", token="https://api.freshbooks.com/auth/oauth/token",
                       scope="user:profile:read user:reports:read user:clients:read user:invoices:read user:bills:read user:bill_vendors:read",
                       revoke="https://api.freshbooks.com/auth/oauth/revoke", files="Reports → Trial Balance, then export for Excel"),
    "wave": dict(name="Wave", read=wave, orgs=wave_orgs, token_style="form",
                 authorize="https://api.waveapps.com/oauth2/authorize/", token="https://api.waveapps.com/oauth2/token/",
                 scope="business:read account:read customer:read vendor:read invoice:read user:read", revoke="https://api.waveapps.com/oauth2/token-revoke/",
                 files="Reports → Trial Balance, then Export"),
    "zoho": dict(name="Zoho Books", read=zoho, orgs=zoho_orgs, scheme="Zoho-oauthtoken", token_style="form", home="https://accounts.zoho.com", extra=dict(prompt="consent"),
                 authorize="https://accounts.zoho.com/oauth/v2/auth", token="/oauth/v2/token", scope_joiner=",",
                 scope="ZohoBooks.settings.READ ZohoBooks.accountants.READ ZohoBooks.contacts.READ ZohoBooks.invoices.READ ZohoBooks.bills.READ",
                 files="Reports → Trial Balance, then Export as CSV"),
    "sage": dict(name="Sage Accounting", read=sage, orgs=sage_orgs, token_style="form", pkce=True, extra=dict(filter="apiv3.1"),
                 authorize="https://www.sageone.com/oauth2/auth/central", token="https://oauth.accounting.sage.com/token",
                 scope="readonly", files="Reporting → Trial Balance, then Export"),
    "netsuite": dict(name="NetSuite", read=netsuite, token_style="basic", pkce=True, scope="rest_webservices",
                     ask=("home", "NetSuite account ID", "In Setup → Company → Company Information", r"[A-Za-z0-9]{3,20}([_-][A-Za-z0-9]{1,10})?"),
                     authorize="https://{home}.app.netsuite.com/app/login/oauth2/authorize.nl",
                     token="https://{home}.suitetalk.api.netsuite.com/services/rest/auth/oauth2/v1/token", files="Reports → Financial → Trial Balance, then Export CSV"),
    "businesscentral": dict(name="Microsoft Dynamics 365 Business Central", read=businesscentral, orgs=central_orgs, token_style="form", pkce=True,
                            ask=("home", "Environment name", "Usually Production", r"[A-Za-z0-9][A-Za-z0-9-]{0,29}"),
                            authorize="https://login.microsoftonline.com/organizations/oauth2/v2.0/authorize",
                            token="https://login.microsoftonline.com/organizations/oauth2/v2.0/token",
                            scope="https://api.businesscentral.dynamics.com/Financials.ReadWrite.All", files="Trial Balance, then Send to → Excel, and save as CSV"),
    "odoo": dict(name="Odoo", read=odoo, orgs=odoo_orgs, key=True,
                 ask=("home", "Odoo address", "yourcompany.odoo.com", r"[a-z0-9][a-z0-9-]{0,62}(\.dev)?\.odoo\.com"),
                 files="Accounting → Reporting → Trial Balance, then XLSX, and save as CSV"),
}


def snapshot(name, api, org, day):
    """Read one company and keep only what Ledger can use."""
    provider = PROVIDERS[name]
    accounts, people, documents, notes = provider["read"](api, org, day)
    foreign = [d for d in documents if str(d["currency"]).upper() not in ("USD", "US DOLLAR") and d["cents"] > 0]
    if foreign:
        notes = notes + [f"{len(foreign)} unpaid in another currency left out of the list. Ledger supports US dollars only."]
    documents = [d for d in documents if d not in foreign and d["cents"] > 0]
    for d in documents:
        for part in ("issued", "due"):
            try:
                d[part] and date.fromisoformat(d[part])
            except ValueError:
                raise TypeError("unexpected date") from None
        if not d["issued"]:
            d["issued"] = day
    return dict(source=provider["name"], date=day, accounts=accounts, contacts=people, documents=documents, notes=notes)
