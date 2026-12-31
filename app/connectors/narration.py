"""narration.py: who was paid, out of the long line of a bank in India: UPI/DR/412345678901/CORNER SHOP/HDFC/shop@okaxis/Payment.
Every bank puts the parts in another order, so the numbers, codes and words of the bank are taken away, and the first name that is left counts."""
import re
WAY = re.compile(r"^\W*(?:(?:TO|BY) TRANSFER\W*|TRF\W*|BY\W+)?(UPI|NEFT|RTGS|IMPS|MMT|ACH|NACH|ECS|POS|PCD|VPS|IPS|VIN|MPS|BIL|BILLPAY|INF|INFT|SI|ECOM|IB|TPT|FT|ONL|NET ?BANKING|PUR|CLG|EMI|ATW|NWD|EAW|ATM|DEBIT CARD|DC)\b", re.I)
CASH = re.compile(r"^\W*(ATW|NWD|EAW|ATM|CASH)\b", re.I)
WORDS = set("UPI UPIAR UPIAB UPIOUT UPIIN NEFT RTGS IMPS MMT ACH NACH ECS POS PCD VPS IPS VIN MPS BIL BILLPAY INF INFT SI ECOM IB TPT FT ONL PUR CLG DEBIT CREDIT CARD DR CR D C P2M P2A P2P P2V TO BY TRANSFER TRF FROM PAY PAYMENT PAID VIA NA NULL MB REF NO INB COLLECT MANDATE INTENT QR TXN REV RETAIL SENT RECEIVED USING BHIM PHONEPE GPAY PAYTM GOOGLEPAY OK NIL MOB IFN IFI IMPSAB OF ON AT AUTOPAY EXECUTE UPIINTENT DCC PURCHASE".split())
BANKS = re.compile(r"^(HDFC|ICICI|ICIC|SBIN?|STATE BANK( OF INDIA?)?|AXIS|UTIB|KOTAK|KKBK|YES|YESB|IDFC|IDFB|IDFC ?FIRST|INDUSIND|INDB|PUNB|PNB|BARB|BOB|CNRB|CANARA|UBIN|UNION|IOBA|IDIB|FDRL|FEDERAL|RATN|RBL|AIRP|PYTM|JIOP|IPOS|CITI|HSBC|SCBL|BANK OF BARODA|PUNJAB NATI\w*|AU|AUBL|BKID|MAHB|CBIN|KARB|DBSS|DEUT)( ?BANK.*)?( LTD.*)?$", re.I)


def who(t):
    """the name, or "" if there is none"""
    t = " ".join(str(t or "").split())
    if not WAY.search(t) or CASH.search(t): return ""
    P = [x.strip(" .*:") for x in re.split(r"[/|]|(?<=\S)-(?=\S)|\s-\s|-(?=\s)|(?<=\s)-|\s{2,}", WAY.sub(lambda m: m.group(0)[m.start(1) - m.start(0):], t))]; best = ""
    for x in P:
        if "@" in x: best = best or re.sub(r"[\d._-]+", " ", x.split("@")[0]).strip(); continue  # an address of UPI, only if no name stands there
        if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", x, re.I) or re.fullmatch(r"[A-Z]{0,8}\d[A-Z0-9]{5,}", x, re.I): continue  # the code of a branch, a reference
        w = [q for q in x.split() if not re.fullmatch(r"[X*\d]{3,}[\dX*]*|\W+", q, re.I)]
        while w and w[0].upper().strip(".:") in WORDS: w.pop(0)
        n = " ".join(w)
        if len(re.sub(r"[^A-Za-z]", "", n)) < 3 or n.upper() in WORDS or BANKS.match(n): continue
        return n[:50]
    return best if len(best) > 3 and not re.fullmatch(r"(paytm|q|bharatpe|gpay)\W*(qr)?.*", best, re.I) else ""
