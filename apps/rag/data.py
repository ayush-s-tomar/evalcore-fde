"""Synthetic company-policy corpus (40 docs) + question set. All data is synthetic (no real company).
Doc = (id, title, text). Question = (question, gold_doc_ids, reference_answer). Empty gold = unanswerable."""

DOCS = [
 ("hr-annual-leave", "Annual Leave Policy", "Full-time employees accrue 24 days of paid annual leave per year, earning 2 days each month. Up to 10 unused days may be carried into the next calendar year, and carried days expire on 31 March. Leave requests longer than 5 consecutive days need manager approval at least 14 days in advance."),
 ("hr-sick-leave", "Sick Leave Policy", "Employees receive 12 days of paid sick leave per year. A medical certificate is required for absences longer than 2 consecutive days. Sick leave does not carry over and cannot be encashed."),
 ("hr-parental-leave", "Parental Leave Policy", "Primary caregivers receive 26 weeks of paid parental leave and secondary caregivers receive 4 weeks. Leave must begin within 6 months of the birth or adoption. Employees should give 8 weeks of notice where possible."),
 ("hr-probation", "Probation Policy", "New hires serve a 90-day probation period. During probation either party may end employment with 7 days of notice. Performance check-ins take place on day 30 and day 75."),
 ("hr-notice-resignation", "Resignation and Notice", "After probation, resigning employees must give 60 days of notice, which the company may waive at its discretion. Unused annual leave, up to 10 days, is paid out at the final basic salary rate. Company property must be returned on the last working day."),
 ("hr-remote-work", "Remote Work Policy", "Employees may work remotely up to 3 days per week with manager approval. Core collaboration hours are 11:00 to 15:00 local time. Fully remote arrangements need VP approval and are reviewed every 6 months."),
 ("hr-performance-review", "Performance Review Process", "Performance reviews are held twice a year, in June and December. Ratings use a 5-point scale. A rating of 2 or below triggers a 60-day improvement plan."),
 ("hr-learning-budget", "Learning and Development Budget", "Each employee has a learning budget of 1,500 USD per calendar year for courses and certifications. Reimbursement requires a completion certificate submitted within 30 days. Employees who leave within 12 months of a reimbursed course repay it pro rata."),
 ("te-air-travel", "Air Travel Policy", "Flights shorter than 6 hours must be booked in economy class. Flights longer than 6 hours may be booked in premium economy. Business class requires CFO approval, and flights should be booked at least 14 days ahead where possible."),
 ("te-hotel-cap", "Hotel Accommodation Cap", "Hotel stays are capped at 180 USD per night in standard cities and 260 USD per night in Tier-1 cities: London, New York, Tokyo and Singapore. Rates above the cap need director approval before booking. Employees should choose hotels within 5 km of the work location."),
 ("te-meals-per-diem", "Meals and Per Diem", "The meal per diem is 60 USD per day for domestic travel and 85 USD per day for international travel. Alcohol is never reimbursable. Client meals are reimbursed at actual cost up to 120 USD per head, with an attendee list attached."),
 ("te-expense-submission", "Expense Report Submission", "Expense reports must be submitted within 30 days of the expense through the Expense Portal. Receipts are required for any expense over 25 USD. Reports more than 60 days old are rejected."),
 ("te-mileage", "Mileage and Vehicle Use", "Personal vehicle use is reimbursed at 0.45 USD per kilometre. Parking and tolls are reimbursed with receipts. Rental cars must be mid-size or smaller unless 3 or more people are travelling."),
 ("te-reimbursement-timing", "Reimbursement Timing", "Approved expenses are reimbursed within 10 business days. Payments above 5,000 USD need finance director sign-off and can take 15 business days. Reimbursements are paid to the bank account on file."),
 ("te-corporate-card", "Corporate Card Policy", "Corporate cards are issued to employees who travel more than 4 times per year. Personal charges on the card must be repaid within 14 days. Lost or stolen cards must be reported within 24 hours."),
 ("it-password", "Password and Authentication Policy", "Passwords must be at least 14 characters long and rotated every 180 days. Multi-factor authentication is mandatory on all systems. The last 12 passwords cannot be reused."),
 ("it-device-policy", "Device Management Policy", "Company laptops are refreshed every 3 years. Personal phones may access email only through the managed mobile app. Lost or stolen devices must be reported to the IT helpdesk within 2 hours."),
 ("it-software-requests", "Software Request Process", "Software requests are submitted through the IT Service Portal and approved within 5 business days. Open-source tools require a security and licence check. Installing unapproved software is prohibited."),
 ("it-data-classification", "Data Classification Standard", "Data is classified as Public, Internal, Confidential or Restricted. Restricted data must be encrypted at rest and in transit. Confidential files may be shared outside the company only under a signed NDA."),
 ("it-incident-response", "Security Incident Response", "Security incidents must be reported to the security team within 1 hour of discovery. Severity 1 incidents open an incident bridge within 30 minutes. A post-incident review is published within 5 business days."),
 ("it-vpn", "VPN Usage", "A VPN is required on public Wi-Fi networks. VPN sessions disconnect after 12 hours and must be re-authenticated. Split tunnelling is disabled for finance systems."),
 ("it-ai-tools", "Acceptable Use of AI Tools", "Employees may use approved AI assistants for drafting and coding. Customer personal data and Restricted data must never be pasted into AI tools. AI-generated code needs human review before it is merged."),
 ("it-email-use", "Email Usage", "Work email must not be auto-forwarded to personal accounts. Mailboxes have a 50 GB size limit. Suspected phishing emails should be reported with the Report Phish button."),
 ("it-backup", "Backup and Recovery", "Production databases are backed up daily and backups are retained for 35 days. Restore drills are run every quarter. Laptop data is not backed up, so work must be stored on approved cloud drives."),
 ("fin-purchase-approval", "Purchase Approval Limits", "Purchases under 1,000 USD need manager approval, purchases from 1,000 to 25,000 USD need director approval, and purchases above 25,000 USD need CFO approval. Purchases above 10,000 USD also require three competitive quotes."),
 ("fin-vendor-onboarding", "Vendor Onboarding", "New vendors must complete a due-diligence form and provide tax documents before the first payment. Onboarding takes 7 business days. Vendors in sanctioned countries are blocked."),
 ("fin-invoice-payment", "Vendor Invoice Payment", "Vendor invoices are paid on net-45 terms. A 2% early-payment discount is taken when an invoice is paid within 10 days. Disputed invoices must be flagged within 5 days of receipt."),
 ("fin-budget", "Annual Budgeting", "Annual budgets are set in October for the fiscal year starting 1 January. Teams may move up to 10% between budget lines without approval. Overspend above 5% of a line needs a variance note."),
 ("fin-petty-cash", "Petty Cash", "Petty cash is capped at 200 USD per office. A single petty cash payment cannot exceed 50 USD. Cash is reconciled every week."),
 ("fin-gifts", "Gifts and Hospitality", "Gifts to clients are limited to 75 USD per person per year. Gifts above 50 USD must be recorded in the gift register. Cash gifts are never allowed."),
 ("ws-fire-safety", "Fire Safety", "Fire drills are held every 6 months. Assembly points are posted at every exit. One floor warden is assigned for every 50 employees."),
 ("ws-visitor", "Visitor Access", "Visitors must register at reception and wear a badge. Visitors are escorted at all times and may not enter the server room. Visitor logs are kept for 12 months."),
 ("ws-first-aid", "First Aid and Injuries", "One trained first aider is required for every 25 employees. First aid kits are inspected monthly. Workplace injuries must be reported within 24 hours."),
 ("ws-working-hours", "Working Hours and Overtime", "Standard working time is 40 hours per week. Overtime above 45 hours per week needs prior approval and is paid at 1.5 times the normal rate. Employees may not work more than 12 consecutive days without a rest day."),
 ("ws-commute", "Parking and Commuting", "Free parking is available for carpool vehicles with 3 or more occupants. The monthly transit pass subsidy is 50 USD. Bicycle storage is available in the basement."),
 ("lg-code-of-conduct", "Ethics and Reporting Misconduct", "Employees must report suspected misconduct within 5 days through the Ethics Hotline. Retaliation against a person who reports is prohibited. Investigations are concluded within 45 days."),
 ("lg-conflict-interest", "Conflict of Interest", "Employees must disclose outside business interests every January. Board seats at other companies need General Counsel approval. Hiring a relative into your own reporting line is prohibited."),
 ("lg-data-privacy", "Data Privacy and Breach Notification", "Customer data subject requests must be answered within 30 days. Personal data is kept for at most 7 years after a contract ends. Data breaches affecting customers must be notified to regulators within 72 hours."),
 ("lg-anti-bribery", "Anti-Bribery Policy", "Facilitation payments are prohibited. Third-party agents need anti-bribery due diligence before engagement. Employees complete anti-bribery training every 12 months."),
 ("lg-records-retention", "Records Retention", "Financial records are retained for 8 years. Employee records are retained for 6 years after termination. Email is auto-deleted after 3 years unless it is under legal hold."),
]

QUESTIONS = [
 ("How many days of paid annual leave do full-time employees get each year?", ["hr-annual-leave"], "24 days"),
 ("How many unused leave days can I carry into next year?", ["hr-annual-leave"], "Up to 10 days"),
 ("Do I need a doctor's note for sick leave?", ["hr-sick-leave"], "Yes, for absences longer than 2 consecutive days"),
 ("How many weeks of paid parental leave does a primary caregiver get?", ["hr-parental-leave"], "26 weeks"),
 ("How long is the probation period for new hires?", ["hr-probation"], "90 days"),
 ("How many days a week can I work from home?", ["hr-remote-work"], "Up to 3 days, with manager approval"),
 ("How often are performance reviews held?", ["hr-performance-review"], "Twice a year, June and December"),
 ("What is the yearly learning budget per employee?", ["hr-learning-budget"], "1,500 USD"),
 ("What class of ticket do I book for a 4-hour flight?", ["te-air-travel"], "Economy"),
 ("What is the maximum hotel rate per night in Tokyo?", ["te-hotel-cap"], "260 USD"),
 ("What is the meal allowance for international travel?", ["te-meals-per-diem"], "85 USD per day"),
 ("By when must I submit an expense report?", ["te-expense-submission"], "Within 30 days of the expense"),
 ("How quickly are approved expenses paid back to me?", ["te-reimbursement-timing"], "Within 10 business days"),
 ("Within how many days must I repay personal charges on my corporate card?", ["te-corporate-card"], "14 days"),
 ("How soon must I report a lost or stolen laptop?", ["it-device-policy"], "Within 2 hours"),
 ("How long must my password be and how often must I change it?", ["it-password"], "14 characters, every 180 days"),
 ("How quickly must a security incident be reported?", ["it-incident-response"], "Within 1 hour"),
 ("Am I allowed to paste customer personal data into an AI assistant?", ["it-ai-tools"], "No"),
 ("How long do we keep production database backups?", ["it-backup"], "35 days"),
 ("Who has to approve a 15,000 USD purchase?", ["fin-purchase-approval"], "Director approval, plus three competitive quotes"),
 ("What payment terms do we use for vendor invoices?", ["fin-invoice-payment"], "Net-45"),
 ("What is the annual limit for gifts to a client?", ["fin-gifts"], "75 USD per person per year"),
 ("After how many hours per week does overtime need approval?", ["ws-working-hours"], "45 hours"),
 ("Within how long must a data breach be reported to regulators?", ["lg-data-privacy"], "72 hours"),
 ("How many years do we keep financial records?", ["lg-records-retention"], "8 years"),
 ("How soon must a workplace injury be reported?", ["ws-first-aid"], "Within 24 hours"),
 # multi-document questions: the answer needs BOTH documents
 ("How much notice do I give if I resign during probation versus after probation?", ["hr-probation", "hr-notice-resignation"], "7 days during probation, 60 days after"),
 ("I'm booking a New York hotel at 240 USD per night. Is that within the cap and how long do I have to claim it?", ["te-hotel-cap", "te-expense-submission"], "Yes, within the 260 USD Tier-1 cap; submit within 30 days"),
 ("My laptop holding Restricted data was stolen on a trip. What reporting deadlines apply?", ["it-device-policy", "it-incident-response"], "Report the device within 2 hours; report the incident to security within 1 hour"),
 ("I want to buy a 12,000 USD software licence. What approvals and quotes do I need?", ["fin-purchase-approval", "it-software-requests"], "Director approval, three quotes, and a request through the IT Service Portal"),
 # unanswerable: the documents say nothing about these (some are deliberately close to real topics)
 ("What is the company's policy on pet insurance for employees?", [], None),
 ("How many stock options do new engineers receive?", [], None),
 ("What is the dress code for client meetings?", [], None),
 ("Does the company offer a sabbatical after 10 years of service?", [], None),
 ("What is the CEO's annual salary?", [], None),
 ("Which vendor runs the cafeteria at headquarters?", [], None),
 ("How many days of paid bereavement leave do employees get?", [], None),
 ("Does the company match 401(k) retirement contributions?", [], None),
]

# Separate DEV set, used only to calibrate the refusal threshold, never for scoring (avoids tuning on the test set).
DEV_QUESTIONS = [
 ("How many days of leave do I earn every month?", ["hr-annual-leave"], None),
 ("What is the limit for a single petty cash payment?", ["fin-petty-cash"], None),
 ("How long is the VPN session before I must log in again?", ["it-vpn"], None),
 ("How often are fire drills held?", ["ws-fire-safety"], None),
 ("When are annual budgets set?", ["fin-budget"], None),
 ("How long are employee records kept after someone leaves?", ["lg-records-retention"], None),
 ("What is the company's policy on tattoos?", [], None),
 ("How many parking spots does the new building have?", [], None),
 ("Does the company offer free gym memberships?", [], None),
 ("What is the maternity hospital partnership programme?", [], None),
]


def chunk_docs(docs=DOCS):
    """Chunk = up to 2 consecutive sentences of one document. Title is kept for context."""
    chunks = []
    for doc_id, title, text in docs:
        sents = [s.strip() + "." for s in text.split(". ") if s.strip()]
        sents = [s[:-1] if s.endswith("..") else s for s in sents]
        for i in range(0, len(sents), 2):
            chunks.append({"chunk_id": f"{doc_id}#{i // 2}", "doc_id": doc_id, "title": title,
                           "text": " ".join(sents[i:i + 2])})
    return chunks
