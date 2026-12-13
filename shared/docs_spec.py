# docs_spec.py: the text of Harbor and Home's help centre (companion repo: ch12/docs_spec.py)
# every entry: id, title, format, status, audience, date, sections of (heading, text)
DOCS = [
 dict(id="returns_2025-01", title="Returns Policy", fmt="html", status="superseded",
      audience="public", date="2025-01-10", sections=[
  ("How long you have", "Items can be returned within 14 days of delivery. The item must be unused and in its original packaging."),
  ("Refunds", "Refunds are paid to the original payment method within 10 business days of the item arriving."),
  ("Return shipping", "Return shipping costs $6.50 unless the item is faulty.")]),
 dict(id="returns_2025-03", title="Returns Policy", fmt="html", status="current",
      audience="public", date="2025-03-04", sections=[
  ("How long you have", "Items can be returned within 30 days of delivery. The item must be unused and in its original packaging. Gift cards cannot be returned."),
  ("Refunds", "Refunds are paid to the original payment method within 5 business days of the item arriving. If you paid with store credit, the refund goes back to your store credit."),
  ("Return shipping", "Return shipping is free for faulty items. For all other returns the return label costs $6.50 and is taken from your refund.")]),
 dict(id="delivery", title="Delivery", fmt="html", status="current", audience="public",
      date="2025-02-20", sections=[
  ("Standard delivery", "Standard delivery takes 5 to 7 working days and is free on orders over $60. Below that amount it costs $4.50."),
  ("Express delivery", "Express delivery takes 2 working days and costs $9.99. It is not available for bulky items such as cabinets."),
  ("Dispatch times", "Orders placed before 2 pm are dispatched the same day. Orders placed after that are dispatched the next working day.")]),
 dict(id="international", title="International Delivery", fmt="html", status="current",
      audience="public", date="2025-02-20", sections=[
  ("Where we deliver", "We deliver to Canada, Germany, Japan, Brazil, Australia and the United Kingdom."),
  ("How long it takes", "International delivery takes 8 to 14 working days, depending on the country and on customs."),
  ("Duties and taxes", "Customers pay import duties and local taxes when the parcel arrives. We cannot estimate them in advance.")]),
 dict(id="giftcards", title="Gift Cards", fmt="html", status="current", audience="public",
      date="2025-01-15", sections=[
  ("Using a gift card", "Gift cards never expire and can be used on any product. Values are from $10 to $500."),
  ("Limits", "Gift cards cannot be exchanged for cash. A lost card cannot be replaced unless you have the order number.")]),
 dict(id="payments", title="Payment Methods", fmt="html", status="current", audience="public",
      date="2025-01-15", sections=[
  ("What we accept", "We accept Visa, Mastercard, bank transfer and Harbor store credit."),
  ("Card safety", "We never store your full card number. Payments are handled by our payment partner.")]),
 dict(id="warranty", title="Warranty", fmt="pdf", status="current", audience="public",
      date="2025-02-01", sections=[
  ("Length of cover", "All products have a 2 year warranty. Lighting products have a 3 year warranty because they are tested for longer."),
  ("What is not covered", "The warranty does not cover damage from misuse, from using the wrong bulb, or from leaving garden items out in storms."),
  ("How to claim", "To claim, send your order number and a photo of the fault to the warranty team. We reply within 3 working days.")]),
 dict(id="loyalty", title="Loyalty Points", fmt="pdf", status="current", audience="public",
      date="2025-01-20", sections=[
  ("Earning points", "You earn 1 point for every $1 spent. Points are added when the return period has ended."),
  ("Spending points", "100 points are worth $5 off your next order. Points expire after 12 months without activity.")]),
 dict(id="privacy", title="Privacy and Your Data", fmt="pdf", status="current", audience="public",
      date="2025-01-05", sections=[
  ("What we keep", "We keep order records for 7 years because of tax rules. We do not sell your data."),
  ("Your rights", "You can ask us to delete your account data at any time. Order records that the law requires us to keep are not deleted until the period ends.")]),
 dict(id="pricematch", title="Price Match", fmt="pdf", status="current", audience="public",
      date="2025-02-10", sections=[
  ("How it works", "We match the price of any listed competitor if you ask within 14 days of purchase. The item must be identical and in stock at the competitor."),
  ("What we cannot match", "We cannot match clearance sales, auctions or prices that include a subscription.")]),
 dict(id="damaged", title="Damaged Items", fmt="pdf", status="current", audience="public",
      date="2025-02-12", sections=[
  ("Reporting damage", "Report damaged items within 48 hours of delivery. Send photos of the item and of the box."),
  ("What happens next", "We send a replacement or give a full refund, whichever you prefer. You do not need to return a badly damaged item.")]),
 dict(id="order_changes", title="Changing or Cancelling an Order", fmt="docx", status="current",
      audience="public", date="2025-01-25", sections=[
  ("Time limit", "You can change or cancel an order within 1 hour of placing it, from your account page."),
  ("After the hour", "After that the order goes to the warehouse and can only be returned once it arrives.")]),
 dict(id="assembly_cove", title="Assembling the Cove Storage Cabinet", fmt="docx", status="current",
      audience="public", date="2025-02-05", sections=[
  ("Before you start", "The Cove storage cabinet needs two people and about 45 minutes to assemble."),
  ("Tools", "A cross head screwdriver is needed. It is not included in the box.")]),
 dict(id="care_lighting", title="Looking After Lamps", fmt="docx", status="current",
      audience="public", date="2025-02-08", sections=[
  ("Bulbs", "The LED bulbs in our lamps last about 25,000 hours. Do not use a bulb above 10 watts in the Nordic table lamp."),
  ("Cleaning", "Switch the lamp off and unplug it before cleaning. Use a dry cloth on the shade.")]),
 dict(id="contact", title="Contact Customer Care", fmt="docx", status="current",
      audience="public", date="2025-01-10", sections=[
  ("Live chat", "Live chat replies in under 2 minutes during opening hours."),
  ("TABLE", [("Day", "Hours"), ("Monday to Friday", "9 am to 6 pm"), ("Saturday", "10 am to 2 pm"), ("Sunday", "Closed")])]),
 dict(id="care_teak", title="Caring for Teak Garden Furniture", fmt="md", status="current",
      audience="public", date="2025-02-14", sections=[
  ("Cleaning", "Clean teak furniture with warm soapy water and a soft brush. Do not use a pressure washer."),
  ("Oiling", "Treat teak with oil twice a year, in spring and in autumn.")]),
 dict(id="care_knives", title="Caring for Kitchen Knives", fmt="md", status="current",
      audience="public", date="2025-02-14", sections=[
  ("Washing", "Wash the knives by hand and dry them straight away. A dishwasher dulls the edge and can damage the handle."),
  ("Storing", "Keep knives in a block or on a magnetic strip, never loose in a drawer.")]),
 dict(id="staff_handbook", title="Staff Handbook: Customer Care", fmt="md", status="current",
      audience="staff", date="2025-03-01", sections=[
  ("Goodwill gestures", "Staff can give a goodwill discount of up to 15 percent without approval. Never offer it first."),
  ("Large refunds", "Refunds above $200 need a team leader's approval. Record the reason in the case notes.")]),
]
BOILER_HTML_NAV = "Home | Shop | Returns | Delivery | Warranty | Gift cards | Contact us | Sign in | Basket"
BOILER_HTML_FOOT = "Harbor and Home Ltd. All rights reserved. Terms of use. Privacy. Cookie settings. Follow us. Sign up for offers and news about delivery and returns."
BOILER_PDF_HEAD = "Harbor and Home Help Centre | Returns | Delivery | Warranty | Contact"
QUESTIONS = [
 ("How many days do I have to return an item?", "within 30 days of delivery", "returns_2025-03"),
 ("How much does express delivery cost?", "costs $9.99", "delivery"),
 ("Is delivery free?", "free on orders over $60", "delivery"),
 ("How long does standard delivery take?", "5 to 7 working days", "delivery"),
 ("Which countries do you deliver to?", "canada, germany, japan", "international"),
 ("How long is the warranty on lamps?", "3 year warranty", "warranty"),
 ("Do gift cards expire?", "never expire", "giftcards"),
 ("Can I cancel my order after placing it?", "within 1 hour of placing", "order_changes"),
 ("Which payment methods do you accept?", "visa, mastercard", "payments"),
 ("How many points is 5 dollars worth in the loyalty scheme?", "100 points are worth $5", "loyalty"),
 ("Do you match competitor prices?", "match the price of any listed competitor", "pricematch"),
 ("How soon must I report a damaged item?", "within 48 hours of delivery", "damaged"),
 ("How do I clean teak garden furniture?", "warm soapy water", "care_teak"),
 ("How long do the LED bulbs in lamps last?", "25,000 hours", "care_lighting"),
 ("How long does it take to assemble the Cove cabinet?", "45 minutes", "assembly_cove"),
 ("How do I wash kitchen knives?", "by hand", "care_knives"),
 ("When is customer care open?", "9 am to 6 pm", "contact"),
 ("How long do you keep my order records?", "7 years", "privacy"),
 ("How are refunds paid?", "original payment method", "returns_2025-03"),
 ("Who pays for return shipping?", "$6.50", "returns_2025-03"),
 ("Do I pay import duties on international orders?", "import duties", "international"),
 ("How long does international delivery take?", "8 to 14 working days", "international"),
 ("What is the cut off time for same day dispatch?", "before 2 pm", "delivery"),
 ("How do I claim on the warranty?", "send your order number and a photo", "warranty"),
]

# ---- real help pages are longer than their one useful sentence, so each page gets
# an overview, a "good to know" paragraph and the standard footer paragraph
GOOD_TO_KNOW = [
 "Your order number is in the confirmation email that we send within a few minutes of your purchase. You can also find it on the orders page of your account, where each order shows its status and the items that it contains.",
 "We pack orders in recycled cardboard and paper tape, and we ask you to recycle the packaging where you live. If an item arrives in a box that is much too large, please tell us, because we use these reports to improve the way that we pack.",
 "Product pages show a photograph, the size and the materials of every item. If you are not sure that something will fit in your room, measure the space first and compare it with the size on the product page before you order.",
 "Our customer care team reads every message, and replies are sent from the same address each time, so a reply always lands in the same email thread. Please do not open a second request for the same problem, as it slows the answer for everyone.",
 "Most of our products are made by small workshops that we have visited. We ask each of them to follow our supplier code, which covers fair pay, safe working conditions and the materials that they are allowed to use.",
 "Sales and special offers change often, and a few of them have their own rules. The rules are always shown beside the offer, and they win over the general text on this page if the two ever differ.",
]
HELP_FOOTER = ("Still need help?", "If your question is not answered here, contact customer care with your order number and a short description of the problem. Our team will reply by email, and you can also use live chat during opening hours. Please keep your confirmation email, as it shows your order number.")
def _expand(i, d):
    intro = ("Overview", f"This page explains {d['title'].lower()} at Harbor and Home. We wrote it for customers who shop with us online and want a clear answer before they decide. The details below apply to orders placed on our website and are checked by our customer care team every few months.")
    gtk = [("Good to know", GOOD_TO_KNOW[(i * 2) % 6]), ("Good to know", GOOD_TO_KNOW[(i * 2 + 1) % 6])]
    d = dict(d); d["sections"] = [intro] + d["sections"] + gtk + [HELP_FOOTER]
    return d
DOCS = [_expand(i, d) for i, d in enumerate(DOCS)]
