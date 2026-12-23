"""Starter accounts for different kinds of business.

Codes 1000, 1010, 1100 and 2000 keep their meaning everywhere because invoices, bills and
cash defaults rely on them. 3900 is reserved for opening balances.
"""
KINDS = ("sole", "partnership", "corporation", "nonprofit")
SELLS = ("services", "goods", "both")

ASSETS = [("1000", "Checking"), ("1010", "Cash on hand"), ("1050", "Savings"), ("1100", "Accounts receivable"),
          ("1300", "Prepaid expenses"), ("1500", "Equipment"), ("1590", "Accumulated depreciation")]
LIABILITIES = [("2000", "Accounts payable"), ("2100", "Credit card"), ("2200", "Sales tax payable"),
               ("2300", "Payroll liabilities"), ("2500", "Loans payable")]
EXPENSES = [("6000", "Rent"), ("6100", "Office supplies"), ("6200", "Utilities"), ("6250", "Insurance"),
            ("6300", "Advertising"), ("6350", "Professional fees"), ("6400", "Software and subscriptions"),
            ("6450", "Bank and card fees"), ("6500", "Wages"), ("6550", "Payroll taxes"), ("6600", "Travel"),
            ("6650", "Meals"), ("6700", "Repairs and maintenance"), ("6750", "Licenses and taxes"),
            ("6800", "Interest"), ("6850", "Depreciation")]
ROLES = {"1050": "Cash", "1200": "Operating", "1300": "Operating", "1590": "Investing", "2200": "Operating",
         "2300": "Operating", "2500": "Financing", "2600": "Financing"}


def build(kind, sells, partners=None):
    """Return (code, name, type) accounts and cash flow roles for a new company."""
    if kind not in KINDS:
        raise ValueError("Choose a type of business.")
    if sells not in SELLS:
        raise ValueError("Choose what the business provides.")
    assets, liabilities, revenue, expenses = list(ASSETS), list(LIABILITIES), [], list(EXPENSES)
    if kind == "sole":
        equity = [("3000", "Owner's capital"), ("3100", "Owner's draws")]
    elif kind == "partnership":
        equity = []
        for i, name in enumerate(partner_names(partners)):
            equity += [(str(3000 + i), f"{name} · Capital"), (str(3100 + i), f"{name} · Draws")]
    elif kind == "corporation":
        equity = [("3000", "Common stock"), ("3050", "Additional paid-in capital"),
                  ("3100", "Dividends and distributions"), ("3200", "Retained earnings")]
        liabilities.append(("2600", "Loans from shareholders"))
        expenses.append(("6900", "Income tax"))
    else:
        equity = [("3000", "Net assets without donor restrictions"), ("3200", "Net assets with donor restrictions")]
        revenue += [("4200", "Contributions"), ("4300", "Grants")]
        expenses.append(("6950", "Fundraising"))
    equity.append(("3900", "Opening balance clearing"))
    if sells != "services":
        assets.append(("1200", "Inventory"))
        revenue.append(("4000", "Sales"))
        expenses.append(("5000", "Cost of goods sold"))
    if sells != "goods":
        revenue.append(("4100", "Program service revenue" if kind == "nonprofit" else "Service revenue"))
    revenue.append(("4900", "Other income"))
    accounts = [(code, name, group) for group, items in (
        ("Asset", assets), ("Liability", liabilities), ("Equity", equity),
        ("Revenue", revenue), ("Expense", expenses)) for code, name in items]
    codes = {a[0] for a in accounts}
    return accounts, {code: role for code, role in ROLES.items() if code in codes}


def partner_names(partners):
    if not isinstance(partners, list) or not 2 <= len(partners) <= 20 or not all(isinstance(p, str) for p in partners):
        raise ValueError("List 2 to 20 partners, one on each line.")
    names = [" ".join(p.split()) for p in partners]
    if not all(0 < len(n) <= 60 for n in names):
        raise ValueError("Use partner names of 1 to 60 characters.")
    if len({n.casefold() for n in names}) != len(names):
        raise ValueError("Give each partner a different name.")
    return names
