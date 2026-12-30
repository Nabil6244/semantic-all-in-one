"""Narration and round data for "Can You Spot Which One Is Missing?" (production brief, 12:00).

Every round: items on the shelf, the target (the one that goes missing), and the narrator lines in order.
A step is one of:
  ("say", text, [(word_prefix, item_index), ...])   narrator line; the item bounces when that word is spoken
  ("hold", seconds)                                   quiet memory hold (spotlight sweeps the shelf)
  ("jingle",)                                         curtain down, sung jingle, curtain up (target removed)
  ("think", seconds)                                  quiet thinking space with a kalimba tick
  ("reveal",)                                         Fizz brings the target back, label, star
"""

ROUNDS = [
    {
        "title": "Round 1: The Toy Shelf", "items": ["duck", "apple", "bus"], "target": 1, "label": "APPLE", "gap": "silhouette",
        "steps": [
            ("say", "Look at our wooden shelf! We have three cozy things to remember. Let's say their names together slowly!", []),
            ("say", "First, a Yellow Duck. Quack, quack!", [("duck", 0)]),
            ("say", "Next, a Red Apple. Crunch, crunch!", [("apple", 1)]),
            ("say", "And third, a Blue Bus. Beep, beep!", [("bus", 2)]),
            ("say", "Let's look one more time. Yellow Duck... Red Apple... Blue Bus.", [("duck", 0), ("apple", 1), ("bus", 2)]),
            ("say", "Got them in your memory?", []),
            ("hold", 3.0),
            ("say", "Now, let's close the curtain!", []),
            ("jingle",),
            ("say", "Peek-a-boo! Open wide! Wait a minute. We see the Yellow Duck... and we see the Blue Bus... hmmm, one thing is missing from the middle!", []),
            ("say", "Can you spot which one is missing?", []),
            ("think", 4.5),
            ("say", "Take a good look. Was it the Yellow Duck? No, the duck is right here! What was right next to the duck?", []),
            ("think", 3.5),
            ("reveal", "Yes! The Red Apple! Look, Fizz was holding the Red Apple! Let's put the Red Apple right back on the shelf. One, two, three. All together again!"),
            ("say", "You earned Star Number One!", []),
        ],
    },
    {
        "title": "Round 2: Animal Friends", "items": ["cat", "frog", "pig"], "target": 1, "label": "FROG", "gap": "silhouette",
        "steps": [
            ("say", "Now let's meet three cute animal friends on the shelf! Look closely.", []),
            ("say", "Here is an Orange Cat. Meow!", [("cat", 0)]),
            ("say", "Next is a Green Frog. Ribbit, ribbit!", [("frog", 1)]),
            ("say", "And over here is a Pink Pig. Oink, oink!", [("pig", 2)]),
            ("say", "Let's remember all three animals. Orange Cat... Green Frog... Pink Pig.", [("cat", 0), ("frog", 1), ("pig", 2)]),
            ("hold", 3.0),
            ("say", "Ready to close the curtain? Close your eyes!", []),
            ("jingle",),
            ("say", "Peek-a-boo! Look at our animal friends! The Orange Cat is still here. Meow! And the Pink Pig is still here. Oink, oink!", []),
            ("say", "Wait... who hopped away? Which animal friend is missing?", []),
            ("think", 4.5),
            ("say", "Think carefully. It's green, and it says ribbit, ribbit!", []),
            ("think", 3.5),
            ("reveal", "You got it! The Green Frog! Ribbit, ribbit! Look, the Green Frog hopped right onto Fizz's head! Hop back onto the shelf, little frog."),
            ("say", "Amazing memory. That's Star Number Two!", []),
        ],
    },
    {
        "title": "Round 3: Yummy Snack Shelf", "items": ["banana", "strawberry", "grapes", "carrot"], "target": 0, "label": "BANANA",
        "gap": "silhouette",
        "steps": [
            ("say", "You are doing so well! Let's try FOUR yummy snacks this time! Look carefully from left to right.", []),
            ("say", "A Yellow Banana.", [("banana", 0)]),
            ("say", "A Red Strawberry.", [("strawberry", 1)]),
            ("say", "Purple Grapes.", [("grapes", 2)]),
            ("say", "And a crunchy Orange Carrot!", [("carrot", 3)]),
            ("say", "Let's say all four one more time. Banana... Strawberry... Grapes... Carrot!", [("banana", 0), ("strawberry", 1), ("grapes", 2), ("carrot", 3)]),
            ("hold", 3.0),
            ("say", "Ready for the curtain? Close your eyes!", []),
            ("jingle",),
            ("say", "Peek-a-boo! Look closely at our snack shelf! Let's check who is still here. Red Strawberry is here. Purple Grapes are here. Orange Carrot is here.", []),
            ("say", "Wait a second. Something is missing on the left side! Which yummy snack is missing?", []),
            ("think", 4.5),
            ("say", "Here's a gentle hint. It's bright yellow, and monkeys love to peel it!", []),
            ("think", 3.5),
            ("reveal", "Yes! The Yellow Banana! Look, Fizz brought the Yellow Banana right back! Let's count our four snacks. One, two, three, four!"),
            ("say", "You earned Star Number Three!", []),
        ],
    },
    {
        "title": "Round 4: Things That Go", "items": ["firetruck", "schoolbus", "sailboat", "train"], "target": 2, "label": "BOAT",
        "gap": "recenter", "intro": "stretch_after",
        "steps": [
            ("say", "That felt so nice! Now let's play Round Four with four fun vehicles. And this time, the shelf will slide together to make it a fun brain puzzle!", []),
            ("say", "Look closely. A Red Fire Truck, a Yellow School Bus, a Blue Sailboat, and a Green Train!", [("fire", 0), ("school", 1), ("sail", 2), ("train", 3)]),
            ("say", "Let's name them together. Fire Truck... School Bus... Sailboat... Train!", [("fire", 0), ("school", 1), ("sail", 2), ("train", 3)]),
            ("hold", 3.0),
            ("say", "Ready? Let's close the curtain!", []),
            ("jingle",),
            ("say", "Peek-a-boo! Oh, look! Only three vehicles are on the shelf. The Red Fire Truck, the Yellow School Bus, and the Green Train!", []),
            ("say", "Which vehicle sailed away?", []),
            ("think", 4.5),
            ("say", "Think about which one floats on the blue water with a big white sail.", []),
            ("think", 3.5),
            ("reveal", "You found it! The Blue Sailboat! Whoosh goes the wind! Fizz gently sails the Blue Sailboat right back onto the shelf!"),
            ("say", "That was a tricky one. You earned Star Number Four!", []),
        ],
    },
    {
        "title": "Round 5: Rainbow Shapes", "items": ["heart", "star", "circle", "triangle", "square"], "target": 1, "label": "STAR",
        "gap": "recenter",
        "steps": [
            ("say", "Hooray, it's our final round! This time we have FIVE colorful shapes on our wooden shelf! Let's count and name every single one.", []),
            ("say", "One, a Red Heart.", [("heart", 0)]),
            ("say", "Two, a Yellow Star.", [("star", 1)]),
            ("say", "Three, a Blue Circle.", [("circle", 2)]),
            ("say", "Four, a Green Triangle.", [("triangle", 3)]),
            ("say", "And five, a Purple Square!", [("square", 4)]),
            ("say", "Look closely one last time. Heart... Star... Circle... Triangle... Square!", [("heart", 0), ("star", 1), ("circle", 2), ("triangle", 3), ("square", 4)]),
            ("hold", 3.0),
            ("say", "Ready for the final curtain? Close your eyes!", []),
            ("jingle",),
            ("say", "Peek-a-boo! Let's check which shapes are still on the shelf. Red Heart is here. Blue Circle is here. Green Triangle is here. Purple Square is here!", []),
            ("say", "Wait a second. One bright shape is missing! Can you spot which shape went hiding?", []),
            ("think", 4.5),
            ("say", "Here's a little twinkle hint. It's yellow, and it shines in the night sky!", []),
            ("think", 3.5),
            ("reveal", "Yay! The Yellow Star! Twinkle, twinkle, little star! Fizz places the Yellow Star right back on the shelf!"),
            ("say", "Look at the top corner. Five out of five golden stars! You did an amazing job today!", []),
        ],
    },
]

INTRO_LINES = [
    "Hi, friend! Welcome to our cozy playroom. Look, here is our friend Fizz the Fox!",
    "Wave hello to Fizz!",
    "Today, Fizz wants to play a gentle memory game called Which One Is Missing? We will look at the pictures on the wooden shelf, "
    "close our soft green curtain, and see which one plays peek-a-boo!",
    "Are your watching eyes ready?",
    "Wonderful. Let's start Round One!",
]

STRETCH_LINES = ["Now let's do one more slow stretch together.", "Breathe in... and out... Wonderful. Now we're calm and ready for Round Four!"]

OUTRO_LINE = "Thank you for playing with Fizz today! Next time, let's play Same or Different? together. Bye-bye!"
