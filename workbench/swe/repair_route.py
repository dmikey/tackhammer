"""Select the source of a repair decision without looking at evaluator labels."""
import re


def strategy(*, reproduced=False, checkout=None, examples=''):
    if reproduced or any(v=='failed' for v in (checkout or {}).values()):
        return 'evidence'
    if re.search(r'(?m)^Failure: .+ expected .+, got .+$',examples) or examples.strip()=='Checks passed.':
        return 'evidence'
    return 'independent'


def retry_steps(mode, failure):
    # A missing header or malformed range calls for a text anchor. Avoid
    # asking for another coordinate when the model has lost its place.
    malformed = re.search(r'\b(?:EDIT|READ)\b|indent|syntax|literal|closed', failure)
    return ('anchor','diagnose') if mode=='independent' or malformed else ('diagnose','anchor')


def expression_request(goal, original, bindings='', examples=''):
    if __package__:
        from .intent_expression import prepare,restore
    else:
        from intent_expression import prepare,restore
    prompt='Repair the expression only. Use SKIP if correct. Goal: '+goal
    if bindings:
        prompt+='\nBindings: '+bindings
    prompt+='\nOriginal: '+original
    mode=strategy(examples=examples)
    if mode=='evidence':
        return mode,prompt+'\n'+examples.strip(),lambda text:text.strip()
    question,mapping,old=prepare(prompt)
    return mode,question,lambda text:restore(text,mapping,old)


def recover(steps, actions, trace, remaining):
    for name in steps:
        if not remaining():
            break
        trace.setdefault('recovery_steps',[]).append(name)
        try:
            result=actions[name]()
        except (ValueError,SyntaxError) as exc:
            trace.setdefault('rejections',[]).append(str(exc)[:180])
            continue
        if result:
            return result
