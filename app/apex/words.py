"""How a stored status, cause or group is worded on screen and in print. The stored word never changes, so old records and the rules keep working."""
import re

SHOWN = {
    "Waiting For Approval": "Pending Approval", "Held Up": "On Hold", "With Customer": "Submitted To Customer", "Done": "Completed", "Live": "Active",
    "Dropped": "Withdrawn", "Refused": "Rejected", "Replaced": "Superseded", "Fixed": "Rectified", "Sent": "Submitted", "To Order": "To Be Ordered",
    "Part Ordered": "Partially Ordered", "Part Received": "Partially Received", "Wasted": "Wastage", "People": "Manpower", "Customer change": "Change by customer",
    "Shared costs": "Common overheads", "Line overheads": "Service line overheads", "Site costs": "Site expenses", "Direct cost": "Direct costs",
}
# the status of an order to a vendor: "Submitted" would mean sent for approval, so an order is Issued
ORDER = {"Sent": "Issued"}
_LOW = {k.lower(): v.lower() for k, v in SHOWN.items()}
_PHRASE = re.compile("|".join(re.escape(k) for k in sorted(SHOWN, key=len, reverse=True) if " " in k))


def official(word, kind=""):
    """The word for one stored value. A longer text, such as a message, only has its two-word statuses changed."""
    w = str(word)
    if kind == "Order to vendor" and w in ORDER:
        return ORDER[w]
    if kind in ("RFQ", "RFQ vendor"):                            # an RFQ is sent to vendors, and not submitted for approval
        return w
    return SHOWN.get(w) or _LOW.get(w) or _PHRASE.sub(lambda m: SHOWN[m[0]], w)
