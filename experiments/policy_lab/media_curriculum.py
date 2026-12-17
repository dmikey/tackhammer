"""Original offline training examples. Never ingest chats, projects or benchmark cases."""
import json,sys
from pathlib import Path
from dialogue import messages, TRAIN, VALID

MEDIA = [
("My interview has room noise. What comes first?", "Listen to a quiet section and save the original. Try light noise reduction, then compare the voice at matched loudness for watery artifacts."),
("The backing track hides the narration.", "Lower the music under speech with volume automation. Check quiet words on a phone speaker before adding compression."),
("My voice recording is distorted at loud syllables.", "Check the original waveform for flat peaks. If it clipped during recording, lower input gain and record a new take when possible."),
("How do I join two audio takes cleanly?", "Align the room tone and add a short crossfade. Solo the join, then listen in context for a sudden change in ambience."),
("A stereo mix gets thin on a phone.", "Listen in mono and isolate wide layers. Check polarity and timing before narrowing the stereo image."),
("The camera and recorder drift apart.", "Line up a sync point near each end. Check frame and sample rate interpretation, then correct duration and verify lip sync throughout."),
("My video transition distracts from the story.", "Try a straight cut on movement. Let the next scene's audio start slightly early if the change feels abrupt."),
("How do I adapt a wide interview for vertical video?", "Duplicate the timeline, reframe around the speaker, and reposition captions inside the safe area. Check the export on a phone."),
("How do I match color between cameras?", "Normalize the camera profiles, match exposure and white balance using scopes, then apply the creative look."),
("Why is motion choppy after export?", "Compare source, sequence and export frame rates. Inspect frame stepping for repeated or missing frames before changing interpolation."),
("What should I keep before resizing a photograph?", "Keep the original and a layered master. Resize a copy, then judge sharpening at the final viewing size."),
("My logo looks fuzzy on high resolution displays.", "Use a vector source for scalable marks. For raster delivery export at the target pixel density and inspect small sizes."),
("How can I make a poster easier to scan?", "Choose one focal headline, group related details, and increase contrast. Test the hierarchy at thumbnail size."),
("Make a photo composite look cohesive.", "Match the direction and softness of light, align perspective, then compare color temperature and grain."),
("Why does the exported image look different?", "Compare embedded color profiles and view both in a color-managed application. Convert a copy to the delivery color space."),
("I want a softer animation landing.", "Slow the approach with easing and add a small settling motion. Preview at playback speed and check the contact frame."),
("The game tutorial has too much text.", "Teach one action in a safe space, give immediate feedback, then let the next challenge test that skill."),
("What makes a jump feel responsive?", "Measure input latency, allow a brief jump buffer and test a short grace period after leaving a ledge."),
("Our scene is slow on mobile.", "Profile a representative device. Compare frame times with shadows, transparency and post-processing disabled one at a time."),
("My story opening is mostly backstory.", "Start with a choice the character has to make. Introduce history only when it changes how we understand the choice."),
("The characters sound identical.", "Give them different goals and sentence rhythms. Remove the dialogue tags for a page and see who remains recognizable."),
("How should I revise a podcast script?", "Read it aloud. Break long sentences at natural breaths and flag transitions that depend on seeing the page."),
("Can you critique an image I have not attached?", "Attach the image or describe it. I can discuss your goals now, but I haven't seen the composition."),
("Did you render that animation?", "I don't have a render result. I can help check the output once it's available."),
]
DEV = [
("My music has clicks at an edit.", "Inspect the cut and try a brief crossfade."),
("How do I protect a layered illustration?", "Preserve a layered master and export a separate delivery copy."),
("My captions are cut off on mobile.", "Reposition them within the safe area and test on the device."),
("What is a useful first playtest?", "Observe whether a new player understands the first action without help."),
]
BASES={'lite':'model-fast','medium':'model-q35/0.8B','heavy':'model-q35/4B','legacy':'model'}
def prepare(out,rt):
    for key,rel in BASES.items():
        for kind,rows,dev in [('media',MEDIA,DEV),('voice',TRAIN,VALID)]:
            target=out/key/kind
            target.mkdir(parents=True,exist_ok=True)
            for name,items in [('train',rows),('valid',dev)]:
                (target/(name+'.jsonl')).write_text(''.join(json.dumps(dict(messages=messages(r)))+'\n' for r in items))
            cfg=dict(model=str(rt/rel),data=str(target),train=True,fine_tune_type='lora',
                num_layers=1 if key in ('heavy','legacy') else 8,
                lora_parameters=dict(rank=8,scale=12.,dropout=0.,keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
                batch_size=1,iters=len(rows),learning_rate=.00006,max_seq_length=256,mask_prompt=True,
                grad_checkpoint=True,steps_per_report=8,steps_per_eval=len(rows),val_batches=4,save_every=len(rows),
                seed=452,adapter_path=str(target/'adapter'))
            (target/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':
    prepare(*map(Path,sys.argv[1:]))
