"""Retrieve a mechanics hint with the task-local Qwen 3.5 projection."""
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).with_name('game-v1')
HINTS={
    'collect':'Spawn several reachable pickups away from the player. On overlap, increase score once and relocate that pickup. Use let points=0 and g.score(++points) inside the hit branch. Initialize the array before the first tick. Mark targets with a bob or spin, flash on contact, test that two distinct pickups increase the total twice.',
    'dodge':'Recycle obstacles beyond the edge, keep a safe starting lane, and end on contact. Telegraph entry with a shadow. Keep a gap wider than the player, use a forgiving hitbox, ramp speed gradually and cap it.',
    'jump':'Use a vertical velocity, gravity and a grounded flag. Jump on a fresh action press. Allow 0.09s after leaving a ledge and buffer jump presses for 0.12s. Land only when crossing the top from above. Keep gaps within horizontal speed times flight time.',
    'shoot':'Give action a short cooldown. Reuse a bounded pool of projectiles. Resolve a hit once, recycle the projectile and count the hit. Use swept collision for fast shots, telegraph incoming attacks and flash the target briefly.',
    'race':'Keep the vehicle visible. Scroll lane markers toward the camera, steer within lanes and advance distance using speed times dt. Smooth steering, brake faster than accelerating. Keep a distant vanishing point and signal turns early.',
    'paddle':'Clamp paddle movement. Reflect the ball only when approaching the contact face. Separate it after impact to avoid a stuck bounce. Use the offset from paddle center for outgoing angle and enforce a minimum vertical speed.',
    'grid':'Operate on integer cells. Act on press edges or a short repeat timer, validate each move, redraw the board and test the goal. Generate solvable puzzles by legal moves from a winning state. Show the cursor, preview a move and never rely on color alone.',
    'scene':'Compose a focal group and supporting details, rotate via user input and keep the subject framed. Separate foreground, middle and distance with value contrast. Use a key light and a subtle rim.'
}

SUFFIX = "\nMain gameplay mechanic:"


# Identify the role of a clause, never a category. The adapter still chooses
# mechanics. Only its short classification input is condensed.
FOCUS = re.compile(
    r"\b(?:gameplay|mechanics?|core loop|objectives?|goal|win condition|"
    r"the player|players|you (?:must|can|control|win by)|where (?:I|you))\b", re.I
)


def inputs(tok, brief, suffix=SUFFIX):
    def encode(text):
        return tok.encode(text, add_special_tokens=False)

    text = brief.strip()
    tokens = encode(text)
    if not tokens:
        return []
    if len(tokens) > 72:
        clauses = re.split(r"(?<=[.!?;])\s+|\n+", text)
        focus = []
        for clause in clauses:
            match = FOCUS.search(clause)
            if match:
                focus.append(clause if len(encode(clause)) <= 44 else clause[match.start():])
        if focus:
            # Keep the opening genre, central instructions and final constraint.
            details = encode("\n" + "\n".join(focus))
            if len(details) > 44:
                details = details[:22] + details[-22:]
            tokens = tokens[:16] + details + tokens[-12:]
        else:
            mid = len(tokens) // 2
            tokens = tokens[:24] + tokens[mid-12:mid+12] + tokens[-24:]
    return tokens + encode(suffix)


def select(engine,model,tok,brief):
    import mlx.core as mx
    if engine.active_adapter is not None or not ROOT.is_dir():return
    cfg=json.loads((ROOT/'adapter_config.json').read_text())
    base=json.loads((engine.HOME/'coding-model.json').read_text())['4B']['sha256']['model.safetensors']
    if cfg['base']!=base or hashlib.sha256((ROOT/'adapters.safetensors').read_bytes()).hexdigest()!=cfg['sha256']:
        return
    ids=inputs(tok,brief,cfg.get('input_suffix',''))
    if not ids:return
    bank=engine.active_bank
    try:
        bank.select(ROOT)
        core=model.language_model.model
        h=core(mx.array([ids]))[0,-1]
        scores=core.embed_tokens(mx.array(cfg['labels'])).astype(mx.float32)@h
        probs=mx.softmax(scores).tolist()
        picks=sorted(zip(probs,cfg['categories']),reverse=True)
        return [label for p,label in picks[:2] if p>=.22]
    finally:
        bank.select(None)
