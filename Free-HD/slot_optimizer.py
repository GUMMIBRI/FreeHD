"""Plan amp replacements without changing the target, editor draft or source files."""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256

from bank import Bank, PRE, pair_name
from firehawk_hd import Trial
from amp_browser import identity
import prox
import sections

FULL, PAIR, PREONLY = "Full amps", "Amp + preamp", "Preamps"

@dataclass(frozen=True)
class Model:
    name:str
    refs:tuple
    source:str
    token:tuple
    trial:bool

@dataclass(frozen=True)
class Option:
    keys:tuple
    used:int
    gap:int
    overflow:int
    credit:int

@dataclass
class Preview:
    original:dict
    plan:dict
    placed:list
    already:list
    skipped:list
    moved:dict
    digest:str

def columns(bank,mode):
    """A pair is one indivisible destination. Shared or opaque records never qualify."""
    if mode not in (FULL,PAIR,PREONLY):raise ValueError("Choose a placement mode.")
    groups=[]
    for key,entry in bank.targets.items():
        if key.endswith(PRE)!=(mode==PREONLY):continue
        group=(key,key+PRE) if mode==PAIR else (key,)
        if all(k in bank.targets and not bank.targets[k].shared for k in group):
            groups.append(group)
    return groups

def unchanged(bank,group):
    return all(bank.targets[k].name==k and (bank.is_stock or bank.matched_name(k)==k)
               for k in group)

def fingerprint(bank,ref):
    src,k=bank.resolve(ref)
    entry=src.entries[k]
    if isinstance(entry,Trial):
        return ("trial",entry.preamp,sha256(entry.data[8:]+entry.route).digest())
    # Controls, active routing and record contents must all agree.
    desc=src.stream[entry.start+4:entry.record].rstrip(b'\0')
    return ("HD",k.endswith(PRE),identity(src,k),sha256(desc).digest())

def model(bank,ref,mode):
    if mode not in (FULL,PAIR,PREONLY):raise ValueError("Unknown model type.")
    refs=(ref,ref+PRE) if mode==PAIR else (ref,)
    src,k=bank.resolve(ref)
    if k not in src.entries or k.endswith(PRE)!=(mode==PREONLY):
        raise ValueError("Choose the matching model type.")
    item=src.entries[k]
    if mode==PAIR and bank.label(ref+PRE)!=item.name+PRE:
        raise ValueError("The amp and preamp have different names.")
    trial=isinstance(item,Trial)
    if trial:
        provider="POD Farm" if item.tone else src.title
    elif not src.is_stock:
        provider=f"{getattr(src,'display_name',src.source.name)}  #{src.numbers[k]:02}"
    else:
        provider=src.device+" stock"
    return Model(pair_name(item.name,mode==PREONLY),refs,provider,
                 tuple(fingerprint(bank,r) for r in refs),trial)

def library(bank,mode):
    """One choice per exact sound and label. The target and stock donors take priority."""
    found={}
    sources=[bank]+sorted(bank.sources.values(),key=lambda s:(
        not getattr(s,'is_stock',False),getattr(s,'device','')!=bank.device,s.digest))
    for src in sources:
        hd=isinstance(src,Bank)
        if not hd and bank.device!="HD Pro X":continue
        for key,entry in src.entries.items():
            if hd:
                if entry.shared or key.endswith(PRE)!=(mode==PREONLY):continue
            elif not isinstance(entry,Trial) or entry.preamp:continue
            ref=bank.reference(src,key+PRE if not hd and mode==PREONLY else key)
            try:m=model(bank,ref,mode)
            except ValueError:continue
            found.setdefault((m.name.casefold(),m.token),m)
    return sorted(found.values(),key=lambda m:(m.name.casefold(),not m.trial,m.source,m.refs))

def same(bank,group,pick,plan):
    """Identify existing copies, including padded or linked conversions after a reopen."""
    for dest,ref,token in zip(group,pick.refs,pick.token,strict=True):
        current=plan.get(dest,dest)
        if current==ref:continue
        if bank.label(current)!=bank.label(ref):return False
        if fingerprint(bank,current)==token:continue
        if not pick.trial or current!=dest:return False
        donor,k=bank.resolve(ref)
        a=bank.targets[dest]
        try:
            selector,_,src=prox.prepare(bank,dest,a,donor.entries[k])
            if bank.stream[a.record+8:a.end]!=src.record(selector):return False
            if not prox.recognized(bank,a,identify=True):return False
        except ValueError:return False
    return True

def fit(bank,group,pick,repack):
    used=gap=overflow=credit=0
    for dest,ref in zip(group,pick.refs,strict=True):
        target=bank.targets[dest]
        donor,k=bank.resolve(ref)
        item=donor.entries[k]
        if isinstance(item,Trial):
            # Includes the final padded route size. Joint repacking is validated
            # after assignment because another full amp may supply the space.
            _,_,item=prox.prepare(bank,dest,target,item)
            if not item.preamp and target.record-target.start==800:credit+=240
        else:
            issue=bank.issue(dest,ref)
            if issue:raise ValueError(issue)
        diff=target.capacity-item.size
        if diff<0:
            if not repack or not isinstance(item,Trial) or not item.preamp:
                raise ValueError("Needs more space. Try allowing preamp repacking.")
            if bank.numbers[dest]==len(bank.inventory):
                raise ValueError("The final record has no verified following boundary.")
            overflow-=diff
        used+=item.size
        gap+=max(0,diff)
    return Option(group,used,gap,overflow,credit+gap-overflow)

def assignment(costs):
    """Rectangular Hungarian algorithm. One row per slot, one column per
    request plus unused options. Non-edges cost more than leaving
    every slot empty, and any extra feasible match beats all fit penalties."""
    n=len(costs)
    if not n or not costs[0]:return {}
    m=len(costs[0])
    limit=max((c for row in costs for c in row if c is not None),default=0)
    skip=(limit+1)*(n+1)
    impossible=skip*(n+1)
    width=m+n
    u=[0]*(n+1)
    v=[0]*(width+1)
    matched=[0]*(width+1)
    via=[0]*(width+1)
    for i in range(1,n+1):
        matched[0]=i
        j=0
        seen=set()
        slack=[impossible*2]*(width+1)
        while matched[j]:
            seen.add(j)
            r=matched[j]
            delta=impossible*2
            for k in range(1,width+1):
                if k in seen:continue
                cost=costs[r-1][k-1] if k<=m else skip
                reduced=(impossible if cost is None else cost)-u[r]-v[k]
                if reduced<slack[k]:
                    slack[k]=reduced
                    via[k]=j
                if slack[k]<delta:
                    delta,next_j=slack[k],k
            for k in range(width+1):
                if k in seen:
                    u[matched[k]]+=delta
                    v[k]-=delta
                else:slack[k]-=delta
            j=next_j
        while j:
            matched[j]=matched[via[j]]
            j=via[j]
    return {k-1:matched[k]-1 for k in range(1,m+1) if matched[k]}

def additions(pick,option):
    return {k:v for k,v in zip(option.keys,pick.refs,strict=True) if k!=v}

def combine(original,placements):
    result=original.copy()
    for m,opt in placements:
        result.update(additions(m,opt))
    return result

def optimize(bank,original,mode,selected,allowed,repack=True):
    """Return a verified preview. Never write files or modify the current plan."""
    original=original.copy()
    bank.validate(original)
    if not repack:
        from pre_space import layout
        if layout(bank,original)[0]:
            raise ValueError("Existing edits already need repacking. Allow it or undo those edits first.")
    allowed=set(allowed)
    groups=columns(bank,mode)
    locked=set(original)
    picks=[]
    seen=set()
    already=[]
    skipped=[]
    for m in selected:
        if len(m.refs)!=(2 if mode==PAIR else 1) or model(bank,m.refs[0],mode)!=m:
            raise ValueError("The source list changed. Reopen Auto-place.")
        duplicate=(m.name.casefold(),m.token)
        if duplicate in seen:
            skipped.append((m,"Duplicate model data in this selection."))
            continue
        seen.add(duplicate)
        found=next((g for g in groups if same(bank,g,m,original)),None)
        if found:
            already.append((m,found))
            locked.update(found)
        else:picks.append(m)
    slots=[g for g in groups if g[0] in allowed and not locked.intersection(g)]
    edges={}
    reasons=[Counter() for _ in picks]
    for j,g in enumerate(slots):
        for i,m in enumerate(picks):
            try:edges[i,j]=fit(bank,g,m,repack)
            except ValueError as exc:reasons[i][str(exc)]+=1
    if not edges:
        for m,errors in zip(picks,reasons):
            skipped.append((m,errors.most_common(1)[0][0] if errors else "No available destination."))
        return Preview(original,original.copy(),[],already,skipped,{},bank.digest)

    # Try a compact fit first, then maximize usable headroom when the suffix
    # of the preamp table needs space. A no-relocation pass is the fallback.
    strategies=["tight"]
    if any(o.overflow for o in edges.values()):strategies+=["space","fixed"]
    maximum=max(o.credit for o in edges.values())
    # Once the number placed is fixed, prefer the user's earliest choices
    # over cheaper later choices. Keep size costs below one priority unit.
    unit=(len(slots)+1)*(2_000_000+maximum+max(o.gap+o.overflow*4 for o in edges.values()))*10000
    def score(i,j,policy):
        o=edges.get((i,j))
        if not o or (policy=="fixed" and o.overflow):return None
        if policy=="space":weight=maximum-o.credit
        else:weight=(1000000 if o.overflow else 0)+o.overflow*4+o.gap
        return i*unit+weight*10000+j

    best=[]
    best_report={}
    failures={}
    last_error=""
    tested=set()
    def verify(candidate):
        candidate.sort(key=lambda pair:bank.numbers[pair[1].keys[0]])
        plan=combine(original,candidate)
        bank.validate(plan)
        _,report=bank.assemble(plan)
        return report

    for policy in strategies:
        pairings=assignment([[score(i,j,policy) for i in range(len(picks))]
                             for j in range(len(slots))])
        marker=tuple(sorted(pairings.items()))
        if not marker or marker in tested:continue
        tested.add(marker)
        proposal=[(picks[i],edges[i,j]) for i,j in marker]
        if len(proposal)<=len(best):continue
        try:
            best_report=verify(proposal)
            best=proposal
            break
        except ValueError as exc:last_error=str(exc)

    # Interdependent DSP routes or space constraints can defeat every
    # independent matching. Try alternatives with credits before deficits.
    if last_error:
        import pre_space
        candidates={i:sorted((v for (a,_),v in edges.items() if a==i),
                             key=lambda o:(o.overflow,-o.credit)) for i in range(len(picks))}
        order=sorted((i for i in candidates if candidates[i]),
                     key=lambda i:(candidates[i][0].overflow,len(candidates[i]),-candidates[i][0].credit))
        used=set()
        accepted=[]
        for i in order:
            m=picks[i]
            for o in candidates[i]:
                if o.keys in used:continue
                attempt=combine(original,accepted+[(m,o)])
                try:
                    bank.validate(attempt)
                    pre_space.layout(bank,attempt)
                except ValueError as exc:
                    failures.setdefault(i,str(exc))
                    continue
                accepted.append((m,o))
                used.add(o.keys)
                break
        if len(accepted)>len(best):
            try:
                report=verify(accepted)
            except ValueError:
                if not best:raise
            else:
                best_report,best=report,accepted

    chosen={m for m,_ in best}
    for i,m in enumerate(picks):
        if m in chosen:continue
        if not any(a==i for a,j in edges):
            why=reasons[i].most_common(1)[0][0] if reasons[i] else "No eligible slot selected."
        else:why=failures.get(i,"No free compatible slot left in this preview.")
        skipped.append((m,why))
    best.sort(key=lambda pair:bank.numbers[pair[1].keys[0]])
    return Preview(original,combine(original,best),best,already,skipped,
                   best_report.get("relocated_bytes_left",{}),bank.digest)

def apply_to_editor(editor,preview):
    if not preview.placed:raise ValueError("No new placements to apply.")
    if not editor.bank or editor.bank.digest!=preview.digest or editor.plan!=preview.original:
        raise ValueError("The draft changed. Create a new preview.")
    editor.bank.validate(preview.plan)
    editor.history[editor.device].append(editor.plan.copy())
    editor.plans[editor.device]=preview.plan.copy()
    first=preview.placed[0][1].keys[0]
    editor.slot=first.removesuffix(PRE)
    editor.mode("Both" if len(preview.placed[0][1].keys)==2 else PRE if first.endswith(PRE) else "")
