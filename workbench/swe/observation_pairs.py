"""Contrast a proved caller violation with an incomplete observation, by domain."""
from random import Random

TRAIN = """
preview|Render a fallback for a missing icon|The view passes None into decode_icon before checking for a path|The view was empty. No request or path was captured
archive|Reject out of range timestamps|The importer calls format_time on year 12000 before validating the year|An import failed. The value of the timestamp was not logged
billing|Skip waived fees|A waived charge enters debit despite the waiver flag being set|A debit appeared but the fee classification was unavailable
audio|Do not play muted clips|Playback starts before checking the mute flag on a muted clip|There was a sound. The recording does not identify the playing track
navigation|Stop at the final slide|Next calls show(index+1) at the last index, outside the array|A meeting ended abruptly. No slide number was saved
inventory|Reserve only available stock|A sold out item enters reserve with a zero available count|An order was rejected. The stock at checkout is unknown
routing|Avoid a second delivery after acknowledgement|Delivery is called with acknowledged=True before that field is tested|Two deliveries appeared. Neither event retained its acknowledgement state
export|Leave original documents alone when the target exists|The orchestration calls overwrite on an occupied path without inspecting it|One document appeared changed. The previous directory listing is unavailable
images|Reject empty crops|A zero width crop reaches resize before dimensions are checked|The canvas was blank. Its input dimensions cannot be recovered
keyboard|Ignore repeats on submit|Repeated key events call submit before the repeat flag is checked|The user saw two forms but the input event trace was disabled
sessions|Only renew an active lease|An expired lease reaches renew despite the active check returning false|Renewal ran. It is unclear which lease was active
reports|Do not email unpublished reports|A draft reaches mailer.send before its publication flag is read|A notification arrived. Its source report was omitted
"""
DEV = """
search|Stop at an exhausted cursor|A null cursor is forwarded to fetch despite its nonempty precondition|The page stopped updating and cursor details were omitted
themes|Apply only valid colors|The caller forwards invalid channel 400 into pack_rgb without checking|The button looks gray. No channel data was available
orders|Never capture cancelled orders|A cancelled order enters capture before checking its status|An order disappeared. There is no transaction or cancellation history
alarms|Do not ring while snoozed|The scheduler invokes ring despite snooze_until being in the future|A user heard a chime but did not report the snooze interval
"""
PROBE = """
geometry|Ignore degenerate triangles|The caller passes three collinear points to a solver requiring positive area|An exception appeared in a diagram. The vertices were not retained
printing|Pause before sending when paper runs out|Dispatcher sends a sheet after the sensor has reported no paper|The device stopped. No sensor history remains
maps|Avoid requesting invalid coordinates|The view sends latitude 115 to the tile server before validation|A gray region appeared. Its location was not included in the report
builds|Do not publish failed builds|A failed build enters publish before status is checked|A package appeared. The associated build result is unavailable
"""


def examples(split):
    rows=[]
    for line in {'train':TRAIN,'dev':DEV,'probe':PROBE}[split].strip().splitlines():
        feature,goal,proved,unclear=line.split('|')
        for attempted in ('Reviewed the entry point.', 'Tried adding telemetry.'):
            for label,observation in [('guard',proved),('abstain',unclear)]:
                rows.append((label,f'Issue: {feature}. {goal}.\nAttempt: {attempted}\nEvidence: {observation}.'))
    Random(431).shuffle(rows)
    return rows
