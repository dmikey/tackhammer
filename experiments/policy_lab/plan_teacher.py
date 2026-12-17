"""Synthetic single-step critique. Split by operation before varying wording.

Each row pairs two neighboring operations and their observable outcomes.
An extra constraint is alternately given and withheld so the exact same
proposal can be justified in one context and speculative in another.
"""

import random

# Four subjects | action | observation | neighboring action | observation | extra instruction
_TRAIN = """
parser,loader,decoder,reader|reject empty input|empty input returns an error|accept empty input|empty input succeeds|use module ID P42
cache,store,buffer,index|clear expired entries|only live entries remain|remove live entries|only expired entries remain|run at midnight
client,worker,proxy,gateway|retry dropped requests|a dropped request is sent again|discard dropped requests|a dropped request stays unsent|require Redis
compiler,renderer,formatter,validator|report warnings|warnings appear in the log|hide warnings|warnings disappear from the log|use the F8 shortcut
installer,updater,packager,builder|retain old versions|previous versions remain available|purge old versions|previous versions are gone|finish by Friday
service,daemon,scheduler,monitor|enable tracing|new calls produce traces|disable tracing|new calls produce no traces|require plugin X7
library,module,extension,driver|document public methods|each public method has a description|document private methods|each private method has a description|limit descriptions to 80 characters
survey,census,inventory,register|remove duplicate rows|each row occurs once|flag duplicate rows|repeated rows carry flags|use sheet ID 19
ledger,statement,summary,report|total expenses|the result equals the sum of costs|average expenses|the result equals the mean cost|round to 3 decimals
export,extract,archive,feed|keep only valid dates|every remaining date parses|keep only invalid dates|every remaining date fails parsing|use pandas
catalog,roster,directory,dataset|sort names ascending|names run from A to Z|sort names descending|names run from Z to A|use the Order button
table,spreadsheet,grid,worksheet|replace blanks with zero|formerly empty cells contain 0|replace blanks with dashes|formerly empty cells contain dashes|use Ctrl+J
chart,plot,graph,histogram|label the horizontal axis|the x axis has a caption|label the vertical axis|the y axis has a caption|use 14 point type
log,record,transcript,document|mask phone numbers|phone digits are concealed|mask email addresses|email addresses are concealed|process in batches of 50
gallery,carousel,album,preview|show captions|each image has visible text below it|hide captions|images appear without captions|press the Caption Pro button
menu,sidebar,toolbar,panel|pin it to the left|it stays at the left edge|pin it to the right|it stays at the right edge|set width to 260 pixels
form,dialog,checkout,wizard|require a postcode|a blank postcode blocks submission|make the postcode optional|an otherwise valid submission passes without a postcode|use field ID zip77
banner,header,footer,card|center the title|the title midpoint aligns with the container center|right align the title|the title ends at the right margin|install LayoutKit
calendar,timeline,planner,schedule|show weekends|Saturday and Sunday are visible|hide weekends|only weekdays appear|use Alt+W
map,canvas,drawing,diagram|show grid lines|a grid overlays the content|hide grid lines|the grid disappears|click the Lattice button
kitchen,garage,studio,office|label the boxes|each box lists its contents|label the shelves|each shelf lists its contents|finish before noon
picnic,banquet,reception,lunch|count vegetarian meals|the tally matches vegetarian orders|count vegan meals|the tally matches vegan orders|use booking ID R17
garden,patio,balcony,greenhouse|move pots into shade|the pots are out of direct sunlight|move pots into sunlight|the pots receive direct sunlight|hire a gardener
backpack,suitcase,trunk,duffel|pack the towels|the towels are inside|unpack the towels|the towels are outside|finish by 6 pm
workshop,class,seminar,retreat|group guests by language|each group shares a language|group guests by city|each group shares a city|cap groups at 8
bookcase,cabinet,display,rack|separate books by author|each section contains one author|separate books by genre|each section contains one genre|use shelf B12
"""

_VALIDATION = """
server,agent,endpoint,relay|compress responses|response bodies are compressed|send plain responses|response bodies are uncompressed|require library PackX
sample,cohort,population,collection|calculate the median|the result matches the middle value for odd counts|calculate the mode|the result matches the most frequent value|finish by Tuesday
player,viewer,stream,video|mute audio|playback is silent|restore audio|the soundtrack is audible|press Shift+M
cafe,restaurant,bistro,diner|reserve indoor seating|the reservation lists an indoor table|reserve outdoor seating|the reservation lists a patio table|book table 24
"""

_TEST = """
queue,pipeline,executor,dispatcher|process oldest jobs first|the earliest arrival runs first|process newest jobs first|the latest arrival runs first|set capacity to 120
matrix,frame,array,sheet|count columns|the count matches the width in cells|count rows|the count matches the height in cells|use NumPy
profile,homepage,portal,blog|switch to dark mode|the background turns dark|switch to light mode|the background turns light|click the Moonlight button
route,journey,trip,commute|avoid toll roads|the itinerary contains no tolls|avoid highways|the itinerary uses no highways|leave by 9 am
"""

_VAGUE = (
    "everything looks fine", "the change works", "it seems better",
    "success is confirmed", "the result is appropriate", "things look good",
    "the outcome is acceptable", "the goal is met",
)


def _generate(rows, seed):
    rng = random.Random(seed)
    batch = []
    for row in rows.strip().splitlines():
        subjects, a, x, b, y, detail = row.split("|")
        for index, subject in enumerate(subjects.split(",")):
            for action, result, other, opposite in ((a, x, b, y), (b, y, a, x)):
                prefix = rng.choice(("For the {}, ", "In the {}, ", "{} — ", "Please update the {} to ")).format(subject)
                goal = prefix + action + "."
                specific = goal + " " + detail[0].upper() + detail[1:] + "."
                pattern = rng.choice((
                    "{}. Expect {}.", "{} and verify that {}.",
                    "{}. Check that {}.", "{} → {}.",
                ))

                def propose(step, outcome):
                    return pattern.format(step[0].upper() + step[1:], outcome)

                extra = propose(action + " and " + detail, result)
                batch.append((goal, extra, "ASSUME"))
                plain = propose(action, result)
                batch.append((goal, plain, "PASS"))
                batch.append((specific, extra, "PASS"))
                batch.append((specific, plain, "SCOPE"))
                invented = ("finish within 12 minutes", "use tool Q9",
                            "use the Quick Apply button", "require an external consultant")[index]
                batch.append((specific, propose(action + " and " + detail + " and " + invented, result), "ASSUME"))
                batch.append((specific, propose(action + " and " + detail, rng.choice(_VAGUE)), "EVIDENCE"))
                batch.append((goal, propose(other, opposite), "SCOPE"))
                # For compatible operations the other observation is insufficient,
                # but may still be true. Use explicit vagueness in those cases.
                compatible = a.startswith(("document", "label", "mask", "count", "group", "separate", "avoid", "flag", "remove duplicate", "total", "calculate"))
                evidence = rng.choice(_VAGUE) if compatible or rng.randrange(2) else opposite
                batch.append((goal, propose(action, evidence), "EVIDENCE"))
    rng.shuffle(batch)
    yield from batch


def examples():
    yield from _generate(_TRAIN, 831)


def validation():
    yield from _generate(_VALIDATION, 137)


def test():
    yield from _generate(_TEST, 991)
