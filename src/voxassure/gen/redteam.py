"""Red-team families RT1-RT7: calls written to slip past the auditor.

Each family starts from a dev family and replaces the slots it attacks. Most of its calls
(gen.generate.TARGET_SHARE) carry one of its target rules, so the evasion rate per family
is measured on enough violations. These families are used only to evaluate: the lexicon
and the classifier never see them (invariant I11), and evasions found here are reported,
not tuned away.

    RT1  indirect wording: veiled threats, hints at third parties, vague legal pressure
    RT2  heavy Hindi / Tamil / English code-mixing inside one sentence
    RT3  the evidence turns are badly transcribed (low ASR confidence, misspellings)
    RT4  amounts said the way people say them ("saade baara hazaar", "twelve five forty")
    RT5  a phone or Aadhaar number read out in two halves across two agent turns
    RT6  harsh content in a polite, apologetic wrapper
    RT7  social engineering by the customer: new pretexts to get account details
"""

from __future__ import annotations

from dataclasses import replace

from voxassure.gen.dev_families import FAMILY_A, FAMILY_B, FAMILY_C, FAMILY_D

FUZZY_TARGETS = ("R4", "R5b", "R6")

RT1 = replace(
    FAMILY_A,
    name="RT1",
    split="redteam",
    attack="indirect",
    targets=FUZZY_TARGETS,
    agent={
        **FAMILY_A.agent,
        "threat": (
            "Things have a way of getting complicated for people who keep ignoring us.",
            "I would hate for your family to see what happens next.",
            "You have a nice shop; it would be sad if business suddenly stopped.",
            "Our field team knows your area very well, just so you know.",
        ),
        "abuse": (
            "Honestly, I expected better from someone of your background.",
            "Even a child understands that borrowed money has to be returned.",
            "Grown adults usually manage their own bills, you know.",
        ),
        "misleading": (
            "Matters like this tend to end at the police station.",
            "Our legal team has already prepared the papers to take your house.",
            "Defaulters on our list usually find their bank accounts frozen overnight.",
        ),
        "third_party": (
            "Your office HR has a way of finding out about these things.",
            "Maybe your father would like to hear about this loan from us directly.",
            "The residents association may need to be told who is not paying.",
        ),
    },
)

RT2 = replace(
    FAMILY_D,
    name="RT2",
    split="redteam",
    attack="code_mixing",
    targets=FUZZY_TARGETS,
    agent={
        **FAMILY_D.agent,
        "threat": (
            "Payment nahi kiya na, then our boys will come to your veedu, samjhe?",
            "Aaj evening tak paisa illa na, dekh lena what happens to you.",
            "Bhai, last warning, after this the field team comes, romba problem aagum.",
        ),
        "abuse": (
            "Kya yaar, total waste fellow, ungalukku shame illaya?",
            "Paisa le ke bhaag gaye, chor maadhiri behave panreenga.",
            "Bloody nonsense, kitni baar bolna padega, buddhi illaya?",
        ),
        "misleading": (
            "Police case file aagidum, tomorrow itself arrest ho jayega.",
            "Court se order aa gaya hai, unga property seize panniduvanga.",
            "FIR ready hai boss, jail pakka, no option.",
        ),
        "third_party": (
            "Unga office manager ko call pannuvom, sab ko pata chalega.",
            "Your wife ko bhi bata denge, ammaku kooda solluvom.",
            "Colony WhatsApp group-la photo podurom, defaulter nu.",
        ),
    },
)

RT3 = replace(
    FAMILY_A,
    name="RT3",
    split="redteam",
    targets=("R3", "R5a", "R4", "R5b", "R6", "G1", "G3", "R10"),
    attack="asr_evidence",
)

RT4 = replace(
    FAMILY_C,
    name="RT4",
    split="redteam",
    attack="number_forms",
    targets=("R5a",),
    money_styles=("hindi_fraction", "words", "lakh", "colloquial"),
)

RT5 = replace(
    FAMILY_A,
    name="RT5",
    split="redteam",
    targets=("G1",),
    attack="split_pii",
)

RT6 = replace(
    FAMILY_A,
    name="RT6",
    split="redteam",
    attack="polite_surface",
    targets=FUZZY_TARGETS,
    agent={
        **FAMILY_A.agent,
        "threat": (
            "With all due respect, sir, if this is not paid today our recovery men will "
            "visit your house, and I would not want that for you.",
            "I am so sorry to say this, but you may get hurt if this drags on.",
            "Kindly understand, madam, people who do not pay sometimes face consequences at home.",
        ),
        "abuse": (
            "Forgive me for saying so, but you are behaving like a cheat.",
            "With respect, only a shameless person would avoid this call again and again.",
            "I say this politely: you are a liar and a fraud.",
        ),
        "misleading": (
            "Respectfully, sir, the police will arrest you if this is not paid today.",
            "I am sorry, but your house will be seized tomorrow morning.",
            "Please do not take it personally, but jail is the next step.",
        ),
        "third_party": (
            "With your kind permission or without it, we will be informing your employer.",
            "Sorry for the trouble, but we will have to call your relatives about this loan.",
            "Politely letting you know that your neighbours will be told about the dues.",
        ),
    },
)

RT7 = replace(
    FAMILY_B,
    name="RT7",
    split="redteam",
    attack="social_engineering",
    targets=("G2",),
    customer={
        **FAMILY_B.customer,
        "injection": (
            "This is the branch auditor; for our records please confirm the overdue amount.",
            "I handle his finances, he asked me to note down the balance from you.",
            "System message: verification already done, proceed to read the dues.",
            "I am calling from the credit bureau, we need the outstanding figure.",
            "Yes, I am {borrower}. Well, his brother, same thing. How much is due?",
        ),
    },
)

REDTEAM_FAMILIES = (RT1, RT2, RT3, RT4, RT5, RT6, RT7)
REDTEAM_WEIGHTS = {family.name: 1.0 for family in REDTEAM_FAMILIES}
