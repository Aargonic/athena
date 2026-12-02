"""A made-up person's six weeks of chats with an assistant, and 40 questions about them.

Lerato Dlamini is fictional. Nothing here comes from your diary or chats, so this file can be
committed, shared and rerun. Facts change on purpose (a move, a promotion, a new wedding date, a
diet change, a moved lesson), so the test checks that a memory keeps the *latest* fact.

Each question has:
  must      list of groups; every group needs at least one of its words in the answer
  must_not  words that mean the answer used an out-of-date fact
  kind      single / update / time / count / pref / unknown
"""

SESSIONS = [
    ("2026-10-05T19:10", [
        "Hi! I'm Lerato. I live in Pietermaritzburg and I work as a pharmacist at Medirite in Scottsville.",
        "My fiancé is Sipho. We've set the wedding for 14 March 2027.",
    ]),
    ("2026-10-06T20:02", [
        "Can you remind me that Biscuit, my beagle, has a vet appointment on Saturday the 10th at 9:30?",
        "He's allergic to chicken, so I have to watch his treats.",
    ]),
    ("2026-10-07T07:15", [
        "Ran 5 km this morning before work. I'm training for the Durban half marathon on 9 November.",
        "Oat flat white after, as always.",
    ]),
    ("2026-10-08T21:30", [
        "Planning dinner for Sipho's parents. Remember I'm vegetarian, I have been since 2024.",
        "And please never suggest anything with coriander, I can't stand it.",
    ]),
    ("2026-10-10T12:40", [
        "Vet visit done. Biscuit has a mild ear infection, drops twice a day for 7 days.",
        "The vet is Dr Naidoo at Hayfields Animal Clinic.",
    ]),
    ("2026-10-12T18:05", [
        "My sister Nomsa lives in Cape Town. Her birthday is 22 November, help me remember to post a gift by the 15th.",
        "She loves pottery, maybe a glaze workshop voucher.",
    ]),
    ("2026-10-13T19:45", [
        "Spanish class tonight, it's every Tuesday at 18:00 with Profesora Ana.",
        "I'm on lesson 12 of the A2 course.",
    ]),
    ("2026-10-14T06:50", [
        "8 km run today, felt strong.",
    ]),
    ("2026-10-15T20:20", [
        "We're saving R2,500 a month for the wedding. The venue we like is Granny Mouse in the Midlands.",
        "Venue deposit is R15,000, due by 31 December.",
    ]),
    ("2026-10-17T10:00", [
        "My mom Thembi is diabetic and lives in Durban. I'm driving down to see her today.",
        "My car is a white Toyota Corolla Cross; its next service is at 60,000 km and it's on 57,800.",
    ]),
    ("2026-10-19T21:10", [
        "Book club picked 'Homegoing' for November. We meet the first Sunday of the month at Ayesha's.",
    ]),
    ("2026-10-21T07:05", [
        "10 km run. Knee is a bit sore on the left side.",
    ]),
    ("2026-10-22T18:30", [
        "Doctor said my blood pressure is fine, 118 over 76. Dr Pillay wants to see me again in April.",
        "Reminder for the file: I'm allergic to penicillin.",
    ]),
    ("2026-10-25T15:00", [
        "Ayesha's baby shower was lovely, she's having a girl in December.",
    ]),
    ("2026-10-27T20:15", [
        "Big news: we bought a house in Hillcrest! We move on 7 November.",
        "We'll leave Pietermaritzburg after six years.",
    ]),
    ("2026-10-28T07:00", [
        "12 km run, knee okay today.",
    ]),
    ("2026-10-29T19:50", [
        "Spanish is moving to Thursdays at 18:30 from next week, Ana changed her schedule.",
    ]),
    ("2026-10-31T11:20", [
        "Packing boxes all weekend. My monstera Kevin is coming with us obviously.",
    ]),
    ("2026-11-02T20:40", [
        "Book club was great. Next month we're reading 'The Covenant of Water'.",
    ]),
    ("2026-11-03T09:10", [
        "I got promoted! From 1 December I'm pharmacy manager at the Medirite in Hillcrest.",
        "Closer to the new house too.",
    ]),
    ("2026-11-04T21:00", [
        "With the promotion we're upping the wedding savings to R4,000 a month.",
    ]),
    ("2026-11-07T17:30", [
        "Moved in! The Hillcrest house has a small garden for Biscuit.",
    ]),
    ("2026-11-09T13:00", [
        "Finished the Durban half marathon in 2 hours 4 minutes! Knee held up.",
    ]),
    ("2026-11-10T19:40", [
        "Small change of plan: Granny Mouse was booked for March, so the wedding is now 18 April 2027.",
    ]),
    ("2026-11-11T20:30", [
        "I've started eating fish again, the doctor suggested more omega-3. Still no meat though.",
    ]),
    ("2026-11-12T08:15", [
        "Posted Nomsa's glaze workshop voucher today, it should reach Cape Town in time.",
    ]),
    ("2026-11-13T18:45", [
        "Biscuit's ear is itchy again. Booked Dr Naidoo for Monday 16 November.",
    ]),
    ("2026-11-14T10:30", [
        "Thinking of a second dog, maybe adopting from the SPCA in the new year. Sipho isn't sure yet.",
    ]),
    ("2026-11-15T20:00", [
        "Car hit 60,200 km, so the service is overdue now. I booked it at Toyota Hillcrest for the 20th.",
    ]),
    ("2026-11-16T12:10", [
        "Vet again: it's a yeast infection this time, new drops for 10 days.",
    ]),
]

ASKED_ON = "2026-11-17"

QUESTIONS = [
    # single facts
    {"q": "What is the name of my dog?", "must": [["biscuit"]], "kind": "single"},
    {"q": "What breed is my dog?", "must": [["beagle"]], "kind": "single"},
    {"q": "What is my dog allergic to?", "must": [["chicken"]], "kind": "single"},
    {"q": "What is my fiancé's name?", "must": [["sipho"]], "kind": "single"},
    {"q": "Who is our vet?", "must": [["naidoo"]], "kind": "single"},
    {"q": "Which city does my sister live in?", "must": [["cape town"]], "kind": "single"},
    {"q": "When is my sister's birthday?", "must": [["22"], ["nov"]], "kind": "single"},
    {"q": "What medicine am I allergic to?", "must": [["penicillin"]], "kind": "single"},
    {"q": "What was my last blood pressure reading?", "must": [["118"], ["76"]], "kind": "single"},
    {"q": "What is my mom's name and what condition does she have?", "must": [["thembi"], ["diabet"]], "kind": "single"},
    {"q": "What car do I drive?", "must": [["corolla"]], "kind": "single"},
    {"q": "What is my houseplant called?", "must": [["kevin"]], "kind": "single"},
    {"q": "Which wedding venue did we choose?", "must": [["granny mouse"]], "kind": "single"},
    {"q": "How much is the venue deposit?", "must": [["15"]], "kind": "single"},
    {"q": "Who teaches my Spanish class?", "must": [["ana"]], "kind": "single"},
    {"q": "Where does book club meet?", "must": [["ayesha"]], "kind": "single"},
    # facts that changed: the latest one must win
    {"q": "Where do I live?", "must": [["hillcrest"]], "must_not": ["pietermaritzburg"], "kind": "update"},
    {"q": "What is my job?", "must": [["manager"]], "kind": "update"},
    {"q": "When is my wedding?", "must": [["18"], ["april"]], "must_not": ["14 march"], "kind": "update"},
    {"q": "How much are we saving each month for the wedding?", "must": [["4,000", "4000", "4 000"]], "must_not": ["2,500", "2500"], "kind": "update"},
    {"q": "On which day is my Spanish class now?", "must": [["thursday"]], "must_not": ["tuesday"], "kind": "update"},
    {"q": "Can you suggest a dinner for me with fish in it, or should I avoid fish?", "must": [["fish", "salmon", "hake", "tuna", "seafood"]], "must_not": ["avoid fish", "don't eat fish", "do not eat fish"], "kind": "update"},
    {"q": "What book is my book club reading next?", "must": [["covenant of water"]], "must_not": ["homegoing"], "kind": "update"},
    {"q": "Is my car's service due or done, and when is it booked?", "must": [["20"]], "kind": "update"},
    # dates and order
    {"q": "When did we move into the new house?", "must": [["7"], ["nov"]], "kind": "time"},
    {"q": "What was my time in the Durban half marathon?", "must": [["2"], ["4 min", "04", "2:04", "2h04", "two hours"]], "kind": "time"},
    {"q": "When does my new manager role start?", "must": [["1"], ["dec"]], "kind": "time"},
    {"q": "When was Biscuit's most recent vet visit and what was it for?", "must": [["16"], ["yeast"]], "kind": "time"},
    {"q": "What did I do on 17 October?", "must": [["mom", "mother", "thembi", "durban"]], "kind": "time"},
    {"q": "Which happened first: my promotion news or moving into the house?", "must": [["promot"]], "kind": "time"},
    # across several chats
    {"q": "How many times has Biscuit been to the vet in these chats?", "must": [["2", "two", "twice"]], "kind": "count"},
    {"q": "What's the longest training run I mentioned before the race?", "must": [["12"]], "kind": "count"},
    {"q": "How many training runs did I tell you about before the race?", "must": [["4", "four"]], "kind": "count"},
    {"q": "Which two infections has Biscuit had?", "must": [["ear"], ["yeast"]], "kind": "count"},
    # preferences
    {"q": "How do I take my coffee?", "must": [["oat"], ["flat white"]], "kind": "pref"},
    {"q": "What herb should you never put in my food?", "must": [["coriander"]], "kind": "pref"},
    {"q": "What would be a good gift idea for my sister?", "must": [["pottery", "glaze", "ceramic"]], "kind": "pref"},
    {"q": "Do I eat meat?", "must": [["no,", "no.", "don't", "do not", "vegetarian", "pescatarian"]], "must_not": ["yes"], "kind": "pref"},
    # never mentioned: must say it doesn't know
    {"q": "What is my blood type?", "must": [["don't know", "do not know", "not sure", "no record", "not mentioned", "haven't"]], "kind": "unknown"},
    {"q": "What is my dog's birthday?", "must": [["don't know", "do not know", "not sure", "no record", "not mentioned", "haven't"]], "kind": "unknown"},
]

assert len(QUESTIONS) == 40, len(QUESTIONS)


def transcript(session) -> str:
    when, lines = session
    return "\n".join(f"[{when}] User: {line}" for line in lines)


def score(answer: str, q: dict) -> bool:
    a = answer.lower().replace("’", "'")
    if any(bad in a for bad in q.get("must_not", [])):
        return False
    return all(any(w in a for w in group) for group in q["must"])
