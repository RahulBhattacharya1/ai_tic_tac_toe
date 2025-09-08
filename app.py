# app.py — Tic Tac Toe (template: remote budget, guardrails, provider switch)  # mirrors your Trip Planner template:contentReference[oaicite:1]{index=1}
import os, time, json, random, datetime as dt, types, urllib.request
from dataclasses import dataclass
from typing import List, Tuple, Optional
import streamlit as st
try:
    from openai import OpenAI
except Exception:
    OpenAI = None

st.set_page_config(page_title="Tic Tac Toe", layout="wide")

BUDGET_URL = os.getenv("BUDGET_URL","https://raw.githubusercontent.com/RahulBhattacharya1/shared_config/main/budget.py")
_DEFAULTS = {"COOLDOWN_SECONDS":30,"DAILY_LIMIT":40,"HOURLY_SHARED_CAP":250,"DAILY_BUDGET":1.00,"EST_COST_PER_GEN":1.00,"VERSION":"fallback-local"}
def _fetch(url:str)->dict:
    mod=types.ModuleType("b"); 
    with urllib.request.urlopen(url,timeout=5) as r: code=r.read().decode()
    exec(compile(code,"b","exec"),mod.__dict__); 
    return {k:getattr(mod,k,_DEFAULTS[k]) for k in _DEFAULTS}
def _cfg(ttl=300):
    now=time.time(); cache=st.session_state.get("_b"); ts=st.session_state.get("_bts",0)
    if cache and (now-ts)<ttl: return cache
    try: cfg=_fetch(BUDGET_URL)
    except Exception: cfg=_DEFAULTS.copy()
    cfg["DAILY_BUDGET"]=float(os.getenv("DAILY_BUDGET",cfg["DAILY_BUDGET"]))
    cfg["EST_COST_PER_GEN"]=float(os.getenv("EST_COST_PER_GEN",cfg["EST_COST_PER_GEN"]))
    st.session_state["_b"]=cfg; st.session_state["_bts"]=now; return cfg
_cfg=_cfg(); COOLDOWN_SECONDS=int(_cfg["COOLDOWN_SECONDS"]); DAILY_LIMIT=int(_cfg["DAILY_LIMIT"])
HOURLY_SHARED_CAP=int(_cfg["HOURLY_SHARED_CAP"]); DAILY_BUDGET=float(_cfg["DAILY_BUDGET"])
EST_COST_PER_GEN=float(_cfg["EST_COST_PER_GEN"]); CONFIG_VERSION=str(_cfg["VERSION"])
def _hour_bucket(now=None): now=now or dt.datetime.utcnow(); return now.strftime("%Y-%m-%d-%H")
@st.cache_resource
def _shared_hourly_counters(): return {}
def _init_rl():
    ss=st.session_state; today=dt.date.today().isoformat()
    if ss.get("rl_date")!=today: ss["rl_date"]=today; ss["rl_calls_today"]=0; ss["rl_last_ts"]=0.0
    ss.setdefault("rl_last_ts",0.0); ss.setdefault("rl_calls_today",0)
def _can():
    _init_rl(); ss=st.session_state; now=time.time()
    rem=int(max(0, ss["rl_last_ts"]+COOLDOWN_SECONDS-now)); 
    if rem>0: return False, f"Wait {rem}s before next move.", rem
    if ss["rl_calls_today"]*EST_COST_PER_GEN>=DAILY_BUDGET: return False, f"Daily cost limit reached (${DAILY_BUDGET:.2f}).",0
    if ss["rl_calls_today"]>=DAILY_LIMIT: return False, f"Daily limit reached ({DAILY_LIMIT}).",0
    if HOURLY_SHARED_CAP>0:
        b=_hour_bucket(); c=_shared_hourly_counters()
        if c.get(b,0)>=HOURLY_SHARED_CAP: return False,"Hourly capacity reached.",0
    return True,"",0
def _record():
    ss=st.session_state; ss["rl_last_ts"]=time.time(); ss["rl_calls_today"]+=1
    if HOURLY_SHARED_CAP>0:
        b=_hour_bucket(); c=_shared_hourly_counters(); c[b]=c.get(b,0)+1

@dataclass
class Move: index:int

WIN = [(0,1,2),(3,4,5),(6,7,8),(0,3,6),(1,4,7),(2,5,8),(0,4,8),(2,4,6)]
def winner(b:List[str])->Optional[str]:
    for a,b2,c in WIN:
        if b[a] and b[a]==b[b2]==b[c]: return b[a]
    return "draw" if all(b) else None
def avail(b): return [i for i,v in enumerate(b) if v==""]
def minimax(b, ai, hu, maxing):
    w=winner(b); 
    if w==ai: return 1,None
    if w==hu: return -1,None
    if w=="draw": return 0,None
    best=None
    if maxing:
        sc=-10
        for i in avail(b):
            b[i]=ai; s,_=minimax(b,ai,hu,False); b[i]=""
            if s>sc: sc, best=s,i
        return sc,best
    else:
        sc=10
        for i in avail(b):
            b[i]=hu; s,_=minimax(b,ai,hu,True); b[i]=""
            if s<sc: sc, best=s,i
        return sc,best
def offline_move(b, ai, hu)->Move:
    _,mv=minimax(b[:],ai,hu,True); 
    if mv is None: a=avail(b); mv=random.choice(a) if a else 0
    return Move(mv)

def call_openai(model,b,ai,hu,temp,max_tokens)->Move:
    api=st.secrets.get("OPENAI_API_KEY",""); 
    if not api: raise RuntimeError("OPENAI_API_KEY missing")
    if OpenAI is None: raise RuntimeError("openai package not available")
    client=OpenAI(api_key=api)
    sys="You play perfect Tic Tac Toe. Return JSON with key 'move' (0..8). No prose."
    usr=f"Board: {b}\nAI: {ai}\nHuman: {hu}"
    r=client.chat.completions.create(model=model,temperature=float(temp),max_tokens=int(max_tokens),
                                     messages=[{"role":"system","content":sys},{"role":"user","content":usr}])
    t=r.choices[0].message.content.strip()
    if t.startswith("```"): t=t.strip("`").split("\n",1)[-1].strip()
    mv=int(json.loads(t).get("move",-1))
    if mv not in avail(b): return offline_move(b,ai,hu)
    return Move(mv)

def h2(txt,col): st.markdown(f"<h2 style='margin:.25rem 0 .75rem 0; color:{col}'>{txt}</h2>", unsafe_allow_html=True)
def card(title, sub=""):
    st.markdown(f"""<div style="border:1px solid #e5e7eb;padding:.75rem 1rem;border-radius:10px;margin:.75rem 0;">
    <div style="font-weight:600">{title}</div>{f'<div style="margin-top:.25rem">{sub}</div>' if sub else ''}</div>""", unsafe_allow_html=True)

st.title("Tic Tac Toe")
with st.sidebar:
    st.subheader("Generator")
    provider = st.selectbox("Provider", ["OpenAI","Offline (rule-based)"])
    model    = st.selectbox("Model (OpenAI)", ["gpt-4o-mini","gpt-4o","gpt-4.1-mini"])
    brand    = "#0F62FE"
    temp     = st.slider("Creativity (OpenAI)",0.0,1.0,0.4,0.05)
    max_tok  = st.slider("Max tokens (OpenAI)",256,2048,600,32)

    _init_rl(); ss=st.session_state
    st.markdown("**Usage limits**")
    st.write(f"<span style='font-size:.9rem'>Today: {ss['rl_calls_today']} / {DAILY_LIMIT}</span>", unsafe_allow_html=True)
    if HOURLY_SHARED_CAP>0:
        used=_shared_hourly_counters().get(_hour_bucket(),0)
        st.write(f"<span style='font-size:.9rem'>Hour: {used} / {HOURLY_SHARED_CAP}</span>", unsafe_allow_html=True)
    est=ss['rl_calls_today']*EST_COST_PER_GEN
    st.markdown(f"<span style='font-size:.9rem'>Budget: ${est:.2f} / ${DAILY_BUDGET:.2f}</span><br/>"
                f"<span style='font-size:.8rem;opacity:.8'>Version: {CONFIG_VERSION}</span>", unsafe_allow_html=True)

gs = st.session_state.setdefault("ttt", {"board":[""]*9,"human":"X","ai":"O","turn":"human","over":False,"result":""})
colA,colB=st.columns([1.2,1])
with colB:
    if st.button("New Game"): gs.update({"board":[""]*9,"turn":"human","over":False,"result":""})
    sym = st.radio("You play as",["X","O"],index=0,horizontal=True)
    if sym!=gs["human"] and not any(gs["board"]): gs["human"]=sym; gs["ai"]="O" if sym=="X" else "X"

def cell(i):
    dis=gs["over"] or gs["board"][i]!="" or gs["turn"]!="human"
    if st.button(gs["board"][i] or " ", key=f"c{i}", use_container_width=True, disabled=dis):
        gs["board"][i]=gs["human"]; gs["turn"]="ai"

c1,c2,c3=st.columns(3)
with c1: cell(0); cell(3); cell(6)
with c2: cell(1); cell(4); cell(7)
with c3: cell(2); cell(5); cell(8)

w = winner(gs["board"])
if w and not gs["over"]:
    gs["over"]=True; gs["result"]="Draw" if w=="draw" else f"{w} wins"

if not gs["over"] and gs["turn"]=="ai":
    ok,msg,_=_can()
    try:
        if provider=="OpenAI" and ok:
            mv=call_openai(model,gs["board"],gs["ai"],gs["human"],temp,max_tok); _record()
        else:
            if provider=="OpenAI" and not ok: st.warning(msg)
            mv=offline_move(gs["board"],gs["ai"],gs["human"])
        gs["board"][mv.index]=gs["ai"]; gs["turn"]="human"
    except Exception as e:
        st.error(f"AI move error: {e}. Using offline logic.")
        mv=offline_move(gs["board"],gs["ai"],gs["human"])
        gs["board"][mv.index]=gs["ai"]; gs["turn"]="human"
    w=winner(gs["board"])
    if w and not gs["over"]:
        gs["over"]=True; gs["result"]="Draw" if w=="draw" else f"{w} wins"

stat = "Your turn" if (not gs["over"] and gs["turn"]=="human") else ("AI thinking..." if not gs["over"] else gs["result"])
card("Game Status", stat)
