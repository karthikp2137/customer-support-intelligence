"""Predefined reply templates (no LLM). The agent always edits/approves before sending."""

_BODY = {
    "Billing and Payments": "I've passed your billing question to our payments team. Could you confirm the invoice "
                            "or transaction date and the last 4 digits of the card used? We'll review the charge and "
                            "update you with the outcome.",
    "Customer Service": "I'm looking into this for you. If you have an order or account reference, please reply "
                        "with it so I can check the details.",
    "General Inquiry": "Here's what I can share right now, and I'll follow up if anything needs checking with "
                       "another team.",
    "Human Resources": "I've routed this to the right team, who will get back to you directly.",
    "IT Support": "Could you tell us the device, operating system and any error message you see? Steps to "
                  "reproduce the problem help us fix it faster.",
    "Product Support": "Could you share the product name/model and what happens when you use it? Screenshots or "
                       "error messages help.",
    "Returns and Exchanges": "I can help with your return or exchange. Please reply with your order number and the "
                             "item(s) involved, and I'll confirm the next steps and any return label.",
    "Sales and Pre-Sales": "Thanks for your interest. I'll share the details you asked about; let me know if you'd "
                           "like a call to go through options.",
    "Service Outages and Maintenance": "We're checking the service status now. If this is affecting you right "
                                       "now, please tell us when it started and what you see; we'll update you "
                                       "as soon as we know more.",
    "Technical Support": "Could you tell us what you were doing when the issue happened, any error message, and "
                         "what you've already tried? We'll investigate from there.",
}
_DEFAULT = "Thanks for reaching out. I'm reviewing your request and will get back to you shortly."


def suggest_response(category: str | None, sentiment: str | None, customer_name: str | None = None) -> str:
    greeting = f"Hi {customer_name.split()[0]}," if customer_name else "Hi,"
    opener = ("I'm sorry for the trouble this has caused, and thank you for your patience."
              if sentiment == "negative" else "Thanks for contacting us.")
    body = _BODY.get(category or "", _DEFAULT)
    return f"{greeting}\n\n{opener} {body}\n\nBest regards,\nSupport Team"
