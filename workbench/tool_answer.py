"""Allow local phrasing while preserving an exact provider reading and attribution."""
import re
from specialist_output import decoded


def render(result, resident, small, progress):
    header, sep, reading = result['answer'].rpartition('\n\n')
    if not sep:
        reading = result['answer']
    try:
        from run import generate
        name = 'Qwen3 '+('0.6B' if small else '4B')
        model,tok = resident(small)
        if getattr(model,'model_type',None)=='qwen3_5':
            name = 'Qwen3.5 0.8B' if small else 'Qwen3.5 4B'
        progress('Writing from verified data · '+name)
        prompt = ('Put a short conversational introduction before the reading. For example, '
                  '"It is Monday at 09:15 UTC." or "Current conditions: Clear 20°C." '
                  'Copy the reading exactly. No other facts or advice.\nSource: '+result['route']+'\nReading: '+reading)
        row = generate(model,tok,prompt,'stream',96)
        answer = decoded(tok.decode(row['ids'])).strip()
        before, present, after = answer.partition(reading)
        if present and re.fullmatch(r"[A-Za-z ’',:\-]{0,65}",before) and after in ('','.'):
            result.update(answer=header+sep+answer,route=name+' · '+result['route'])
            return result
    except (ImportError,RuntimeError,OSError,ValueError,KeyError):
        pass
    progress('Using the original verified reading')
    return result
