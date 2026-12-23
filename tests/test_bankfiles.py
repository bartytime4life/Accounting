import unittest

from src import bankfiles


def read(raw, order="MDY", start="2026-01-01", end="2026-01-31"):
    rows, outside = bankfiles.read(raw, order, start, end)
    return [(r["day"][5:], r["memo"], int(r["cents"])) for r in rows] + ([outside] if outside else [])


OLD_OFX = """OFXHEADER:100
DATA:OFXSGML

<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><CURDEF>USD<BANKACCTFROM><BANKID>1<ACCTID>99</BANKACCTFROM><BANKTRANLIST><DTSTART>20260101<DTEND>20260131
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260105120000[-5:EST]<TRNAMT>-40.25<FITID>A1<NAME>SHELL OIL &amp; GAS<MEMO>SHELL OIL &amp; GAS AUSTIN</STMTTRN>
<STMTTRN><TRNTYPE>CREDIT
<DTPOSTED>20260106
<TRNAMT>500.0000
<FITID>A2
<NAME>DEPOSIT
<MEMO>Branch 12
</STMTTRN>
<STMTTRN><TRNTYPE>CHECK<DTPOSTED>20260201<TRNAMT>-9<FITID>A3<NAME>Check</STMTTRN>
</BANKTRANLIST><LEDGERBAL><BALAMT>1.00</LEDGERBAL></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>"""


class BankFiles(unittest.TestCase):
    shell, deposit = ("01-05", "Shell", -4025), ("01-06", "Deposit", 50000)

    def test_layouts_that_mean_the_same(self):
        for name, raw in dict(
            trailing_comma="Details,Posting Date,Description,Amount,Type,Balance,Check or Slip #\nDEBIT,01/05/2026,Shell,-40.25,ACH_DEBIT,9.75,,\n"
                           "CREDIT,01/06/2026,Deposit,500.00,ACH_CREDIT,509.75,,\n",
            summary_first='Description,,Summary Amt.\nBeginning balance as of 01/01/2026,,"50.00"\nTotal credits,,"500.00"\n\nDate,Description,Amount,Running Bal.\n'
                          '01/01/2026,Beginning balance as of 01/01/2026,,"50.00"\n01/05/2026,"Shell","-40.25","9.75"\n01/06/2026,"Deposit","500.00","509.75"\n',
            no_header='"01/05/2026","-40.25","*","","Shell"\n"01/06/2026","500.00","*","","Deposit"\n',
            unsigned="Account Number,Transaction Description,Transaction Date,Transaction Type,Transaction Amount,Balance\n"
                     "1234,Shell,01/05/26,Debit,40.25,9.75\n1234,Deposit,01/06/26,Credit,500,509.75\n",
            two_columns='Date;Description;Withdrawals;Deposits\n01/05/2026;Shell;$40.25;\n01/06/2026;Deposit;;"$500.00"\n',
            negative_withdrawals="Date\tMemo\tAmount Debit\tAmount Credit\n2026-01-05\tShell\t-40.25\t\n2026-01-06 00:00:00\tDeposit\t\t500.00\n",
            words='Date,Name,Amount\n"Jan 5, 2026",Shell,(40.25)\n06-Jan-2026,Deposit,500.00 USD\n',
            short_row="Date,Description,Amount,Note\n1/5/2026,Shell,\u221240.25\n1/6/2026,Deposit,500,x\n",
        ).items():
            with self.subTest(name):
                self.assertEqual(read(raw), [self.shell, self.deposit])

    def test_ofx(self):
        self.assertEqual(read(OLD_OFX), [("01-05", "SHELL OIL & GAS AUSTIN", -4025), ("01-06", "DEPOSIT Branch 12", 50000), 1])
        self.assertEqual([r["ref"] for r in bankfiles.read(OLD_OFX, "MDY", "2026-01-01", "2026-01-31")[0]], ["A1", "A2"])
        newer = OLD_OFX.replace("<TRNAMT>-40.25", "<TRNAMT>-40.25</TRNAMT>").replace("<FITID>A1", "<FITID>A1</FITID>")
        self.assertEqual(read(newer), read(OLD_OFX))
        for change, message in ((("</OFX>", "<ACCTID>100</OFX>"), "several accounts"), (("<CURDEF>USD", "<CURDEF>CAD"), "US dollars"),
                                (("20260105120000", "soon"), "Transaction 1"), (("<FITID>A2", "<FITID>A1"), "Repeated transaction ID")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                read(OLD_OFX.replace(*change))

    def test_leaves_out_other_months_but_not_all(self):
        raw = "Date,Memo,Amount\n12/31/2025,Old,1\n01/05/2026,Shell,-40.25\n02/01/2026,New,2"
        self.assertEqual(read(raw), [self.shell, 2])
        with self.assertRaisesRegex(ValueError, "None of the transactions"):
            read(raw, start="2026-03-01", end="2026-03-31")

    def test_refuses_what_it_cannot_be_sure_of(self):
        for raw, message in (("", "empty"), ("hello", "Expected columns"), ("Date,Memo,Amount,Debit,Credit\n", "one amount format"),
                             ("Date,Memo,Amount,Amount\n", "distinct"), ("01/05/2026,5.00,6.00,Shell", "Expected columns"),
                             ("Date,Memo,Amount\n01/05/2026,Shell,", "CSV line 2"), ("Date,Memo,Amount\n01/05/2026,,5", "Check description"),
                             ("Date,Memo,Debit,Credit\n01/05/2026,A,5,\n01/06/2026,B,-5,", "one positive"), ('Date,Memo,Amount\n01/05/2026,"A,5', "CSV"),
                             ("Date,Memo,Amount\n13/05/2026,A,5", "Invalid date"), (None, "Choose a CSV")):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, message):
                read(raw)
        # A column that doesn't say debit or credit on every row can't give the direction.
        self.assertEqual(read("Date,Memo,Amount,Type\n01/05/2026,A,5,Debit\n01/06/2026,B,6,Other"), [("01-05", "A", 500), ("01-06", "B", 600)])
        for bad in ("", "$", ".", "-", "1,00", "1.234", "--5", "5-", "1e5"):
            with self.subTest(bad), self.assertRaises(ValueError):
                bankfiles.cents(bad)
        self.assertEqual([bankfiles.cents(v) for v in (".50", "- $5.00", "$-5", "+1,234.5")], [50, -500, -500, 123450])


if __name__ == "__main__":
    unittest.main()
