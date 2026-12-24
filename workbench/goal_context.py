"""Deterministic, bounded projection of host evidence, separate from model memory."""
import re


def progress_answer(request):
    """Answer a status question from saved evidence without giving it action authority."""
    text=request.get('instruction','').strip()
    if (not request.get('_interactive') or request.get('operation') not in ('chat','side')
            or any(request.get(k) for k in ('scheduled_delivery','pending_tool','timer_candidate','relative','image_notes','pdf_pages','handoffs'))
            or not re.fullmatch(r"(?i)(?:where (?:were we|did we (?:stop|leave off))|what(?:'s| is) left|how far did (?:we|you) get|what (?:have you|did you) (?:finish|complete)|show (?:our |the )?(?:saved )?progress)[?.! ]*",text)):
        return
    refs=request.get('mcp_refs') or []
    if not refs:return
    latest=refs[-1]
    key=latest.get('server')
    keys=request.get('mcp_keys') or []
    if not key or key!=request.get('mcp_context') or keys.count(key)!=1:return
    if latest.get('workflow')=='batch' and latest.get('thread')==request.get('session_id'):
        from goal_ledger import Plan
        try:plan=Plan.load(latest['snapshot'])
        except (KeyError,ValueError,TypeError):return
        if plan.server!=key:return
        answer=f'Last saved progress: {plan.index} of {len(plan.items)} items verified.'
        if plan.phase!='complete':
            label='Needs verification' if plan.phase=='uncertain' else 'Next'
            answer+=f" {label}: "+str(plan.items[plan.index].get('title',''))[:120]
        return dict(route='Saved progress',answer=answer,_receipt='waiting',mcp_context=key,mcp_receipt=latest)
    if latest.get('workflow')=='created_items':
        ids=[latest.get(f'item_{i}') for i in range(1,13)]
        ids=[v for v in ids if v and re.fullmatch(r'[a-zA-Z0-9_.:-]{1,160}',v)]
        if ids:return dict(route='Saved progress',answer='The last submission returned '+', '.join(ids)+'.',
                           _receipt='returned',mcp_context=key)
