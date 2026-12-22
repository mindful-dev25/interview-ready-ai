"""How much text a request may contain, since stored and prompted text costs money and server time.

``frontend/lib/limits.ts`` repeats the ones users can run into, to warn before anything is sent.
This module imports nothing, so the PDF process that needs one of these limits starts quickly.
"""

# Around 8,000 words: room for a long academic CV or a posting pasted with the page around it.
MAX_RESUME_CHARS = 50_000
MAX_JOB_TEXT_CHARS = 50_000
MAX_JOB_URL_CHARS = 2_000
# Drafts are 3-5 sentences, so these leave plenty of room for a hand-written answer and feedback on it.
MAX_ANSWER_CHARS = 10_000
MAX_REVIEWER_NOTES_CHARS = 2_000
# Names, ids and tags.
MAX_SHORT_FIELD_CHARS = 300
