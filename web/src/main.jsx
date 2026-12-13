import React, {useEffect, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';

const compoundColours = {SOFT:'#ef746a',MEDIUM:'#eed266',HARD:'#e2e8e5',UNKNOWN:'#81908a'};
const initial = {driver:'VER',after_lap:35,target_compound:'SOFT',wait_laps:3,horizon:12,pit_loss_s:22,warmup_s:0.8,fuel_effect:-0.04};
const num = (value,digits=2) => Number(value).toFixed(digits);
const signed = value => `${value>=0?'+':''}${num(value)}`;

async function api(path, options={}) {
  const response = await fetch(path,options);
  const payload = await response.json();
  if (!response.ok) {
    const message = typeof payload.detail==='string' ? payload.detail : payload.detail?.map(x=>x.msg).join(' / ');
    throw new Error(message || 'Something went wrong. Please try again.');
  }
  return payload;
}

function TrackMark(){return <svg viewBox="0 0 240 150" aria-hidden="true" className="track-mark"><path d="M25 104 45 117 79 113 89 92 124 93 143 115 170 103 176 75 212 64 204 42 185 32 156 39 145 64 112 61 87 36 65 34 48 48 53 74 30 81Z"/><path className="track-accent" d="m25 104 20 13 34-4 10-21 35 1"/><path className="start-line" d="m33 105-7 12"/></svg>}

function Compound({name}){return <span className="compound"><i style={{background:compoundColours[name] || '#81908a'}}/>{name.toLowerCase()}</span>}
function PanelHeading({index,title,aside}){return <div className="panel-heading"><h2><span>{index}</span>{title}</h2>{aside && <span className="micro">{aside}</span>}</div>}
function Metric({label,value,unit,note}){return <div className="metric"><p>{label}</p><strong>{value}<small>{unit}</small></strong>{note && <span>{note}</span>}</div>}

function DeltaChart({result}) {
  const width=760,height=245,left=54,right=24,top=24,bottom=42;
  const data=[{lap:result.request.after_lap,delta:0},...result.pit_now.laps.map((row,index)=>({lap:row.lap,delta:result.stay_out.laps[index].cumulative_s-row.cumulative_s}))];
  const values=data.map(d=>d.delta), lo=Math.min(-3,...values)-2, hi=Math.max(3,...values)+2;
  const x=lap=>left+(lap-data[0].lap)/(data.at(-1).lap-data[0].lap)*(width-left-right);
  const y=value=>top+(hi-value)/(hi-lo)*(height-top-bottom);
  const ticks=Array.from({length:5},(_,i)=>lo+(hi-lo)*i/4);
  const zero=y(0);
  const line=data.map((d,i)=>`${i?'L':'M'}${x(d.lap)},${y(d.delta)}`).join(' ');
  return <div className="chart-wrap"><svg role="img" aria-label="Simulated cumulative time gap. Positive values favour pitting now." viewBox={`0 0 ${width} ${height}`}>
    <defs><linearGradient id="gapFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#c8f36b" stopOpacity="0.2"/><stop offset="100%" stopColor="#c8f36b" stopOpacity="0.01"/></linearGradient></defs>
    {ticks.map((t,i)=><g key={i}><line x1={left} x2={width-right} y1={y(t)} y2={y(t)} className="grid-line"/><text x={left-12} y={y(t)+4} textAnchor="end">{num(t,0)}s</text></g>)}
    <line x1={left} x2={width-right} y1={zero} y2={zero} className="zero-line"/>
    <path d={`${line} L${x(data.at(-1).lap)},${zero} L${x(data[0].lap)},${zero} Z`} fill="url(#gapFill)"/>
    <path d={line} className="delta-line"/>
    {data.filter((_,i)=>i===0 || i===data.length-1 || i%3===0).map(d=><g key={d.lap}><text x={x(d.lap)} y={height-13} textAnchor="middle">L{d.lap}</text></g>)}
    <circle cx={x(data.at(-1).lap)} cy={y(data.at(-1).delta)} r="5" fill="#c8f36b"/>
  </svg><div className="chart-caption"><span><i className="line-key"/>Delayed stop minus immediate stop</span><span>Positive = pit now ahead</span></div></div>
}

function PaceChart({result}) {
  const points=result.actual_laps.filter(d=>d.clean && d.lap_time_s!==null);
  if(points.length<2) return <p>No clean pace points at this decision.</p>;
  const width=680,height=180,left=48,right=18,top=18,bottom=30;
  const times=points.map(p=>p.lap_time_s),lo=Math.min(...times)-.5,hi=Math.max(...times)+.5;
  const x=l=>left+(l-1)/Math.max(1,result.request.after_lap-1)*(width-left-right);
  const y=t=>top+(hi-t)/(hi-lo)*(height-top-bottom);
  return <svg className="pace-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Observed clean lap times up to the selected decision only">
    {[0,.5,1].map(f=><g key={f}><line x1={left} x2={width-right} y1={y(lo+(hi-lo)*f)} y2={y(lo+(hi-lo)*f)} className="grid-line"/><text x={left-8} y={y(lo+(hi-lo)*f)+4} textAnchor="end">{num(lo+(hi-lo)*f,1)}</text></g>)}
    {points.map(p=><circle key={p.lap} cx={x(p.lap)} cy={y(p.lap_time_s)} r="3.2" fill={compoundColours[p.compound] || '#aaa'}><title>Lap {p.lap}: {num(p.lap_time_s,3)} seconds / {p.compound}</title></circle>)}
    {[1,Math.round(result.request.after_lap/2),result.request.after_lap].map(l=><text key={l} x={x(l)} y={height-7} textAnchor="middle">L{l}</text>)}
  </svg>
}

function Evaluation({report,busy,error,onRetry}) {
  if(busy) return <div className="empty panel"><div className="spinner"/><h2>Walking the race forward</h2><p>Fitting seven historical prefixes and scoring later laps.</p></div>;
  if(error) return <div className="empty panel"><h2>Evaluation unavailable</h2><p>{error}</p><button onClick={onRetry}>Try again</button></div>;
  if(!report) return null;
  const improvement=report.relative_mae_change_pct;
  return <div className="evaluation">
    <section className="panel"><PanelHeading index="01" title="A prediction has to earn its place" aside="CHRONOLOGICAL EVALUATION"/><p className="section-intro">Fit on the past. Score later laps. Compare both models on exactly the same observations.</p>
      <div className="metrics three"><Metric label="Pace model / MAE" value={num(report.model_mae_s,3)} unit="s" note="Lower is better"/><Metric label="Flat-pace baseline / MAE" value={num(report.baseline_mae_s,3)} unit="s" note="Same fuel assumption"/><Metric label={improvement>=0?'Lower error vs baseline':'Higher error vs baseline'} value={num(Math.abs(improvement),1)} unit="%" note="This race and protocol only"/></div>
    </section>
    <section className="panel"><PanelHeading index="02" title="Seven cutoffs. No shuffled laps." aside={`${report.test_laps} SCORED LAPS`}/><div className="table-scroll"><table><thead><tr><th>Reference lap</th><th>Past training laps</th><th>Later test laps</th></tr></thead><tbody>{report.folds.map(f=><tr key={f.cutoff_lap}><td>Lap {f.cutoff_lap}</td><td>{f.training_laps}</td><td>{f.test_laps}</td></tr>)}</tbody></table></div></section>
    <section className="panel method-note"><h3>What this result supports</h3><p>{report.scope}</p><p>{report.drivers} drivers, {report.folds.length} expanding prefixes, {report.test_laps} distinct scored laps. Target laps stay within the same stint; pit, flag and unsupported states are excluded. These errors evaluate pace predictions, not the outcome of an unrun pit strategy.</p><details><summary>Evaluation boundaries and exclusions</summary><ul>{report.limitations.map(s=><li key={s}>{s}</li>)}</ul><div className="exclusions">{Object.entries(report.skipped).map(([key,value])=><span key={key}>{key.replaceAll('_',' ')}: {value}</span>)}</div></details></section>
  </div>
}

function Method(){return <div className="method-grid"><section className="panel"><span className="eyebrow">01 / OBSERVE</span><h2>Freeze the race clock.</h2><p>The selected driver's completed lap defines a timestamp. Only laps completed by that timestamp can enter training, including laps from other cars.</p><p>Race data comes from public OpenF1 historical records. Finalized quality fields may contain retrospective corrections; this is a historical replay, not an as-received live feed.</p></section><section className="panel"><span className="eyebrow">02 / ESTIMATE</span><h2>Make the assumptions visible.</h2><p>Adjacent clean laps within a stint estimate each compound's pace-age effect after an assumed fuel correction. A regularized additive model fits driver and compound offsets.</p><p>Traffic, track evolution and warming can affect the slope. It is an observed pace-age effect, not an isolated measurement of tyre degradation.</p></section><section className="panel"><span className="eyebrow">03 / COMPARE</span><h2>Two stops. One equal horizon.</h2><p>Compare a stop now with a stop after a chosen delay. Each option pays one identical pit loss and assumes fresh target tyres, green running and no traffic interaction.</p><p>The shared pit and warm-up costs cancel in the final gap. They still change the path. Nine sensitivity cases vary the old/new compound slopes independently.</p></section><section className="panel"><span className="eyebrow">04 / CHALLENGE</span><h2>Measure the forecast.</h2><p>Expanding time cutoffs score subsequent, supported same-stint laps against a driver/compound median baseline. Both models use the same labels and fuel assumption.</p><p>A simulated alternate strategy has no observed outcome. The first version makes no whole-race optimum, finishing-position or multi-circuit performance claim.</p></section></div>}

function App(){
  const [sessions,setSessions]=useState([]),[session,setSession]=useState(''),[metadata,setMetadata]=useState(null);
  const [form,setForm]=useState(initial),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [tab,setTab]=useState('replay'),[report,setReport]=useState(null),[evalBusy,setEvalBusy]=useState(false),[evalError,setEvalError]=useState('');
  const [loading,setLoading]=useState(true),[dirty,setDirty]=useState(false);
  const generation=useRef(0), evalGeneration=useRef(0);
  useEffect(()=>{api('/api/sessions').then(rows=>{setSessions(rows);if(rows.length)setSession(rows[0].key)}).catch(e=>setError(e.message)).finally(()=>setLoading(false))},[]);
  useEffect(()=>{
    if(!session)return;
    let alive=true; generation.current++;evalGeneration.current++;
    setResult(null);setReport(null);setError('');setEvalError('');setMetadata(null);setDirty(false);
    api(`/api/sessions/${session}`).then(data=>{if(alive){setMetadata(data);setForm(initial);run(initial,session)}}).catch(e=>{if(alive)setError(e.message)});
    return ()=>{alive=false};
  },[session]);
  async function run(next=form,key=session){
    const id=++generation.current;setBusy(true);setError('');
    try {const data=await api('/api/simulate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...next,session:key})});if(id===generation.current){setResult(data);setDirty(false)}}
    catch(e){if(id===generation.current){setError(e.message);setResult(null)}}
    finally{if(id===generation.current)setBusy(false)}
  }
  async function score(){
    const id=++evalGeneration.current;setEvalBusy(true);setEvalError('');
    try {const data=await api(`/api/evaluate/${session}?fuel_effect=${form.fuel_effect}`);if(id===evalGeneration.current)setReport(data)}catch(e){if(id===evalGeneration.current)setEvalError(e.message)}finally{if(id===evalGeneration.current)setEvalBusy(false)}
  }
  function change(key,value){generation.current++;setBusy(false);setForm(f=>({...f,[key]:value}));setDirty(true);if(key==='fuel_effect')setReport(null)}
  useEffect(()=>{if(tab==='evaluation' && session && !report)score()},[tab,session,form.fuel_effect]);
  const maxLap=metadata ? Math.max(5,Math.min(metadata.total_laps-form.horizon,metadata.drivers.find(d=>d.code===form.driver)?.last_lap || metadata.total_laps)) : 45;
  const request=result?.request;
  const range=result?.sensitivity;
  function exportResult(){if(!result)return;const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=`pitwall-${result.request.driver}-lap${result.request.after_lap}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
  return <div className="app-shell">
    <header className="topbar"><a className="brand" href="/" aria-label="PitWall home"><span className="brand-mark">P<span>/</span></span><strong>PITWALL<span>STRATEGY LAB</span></strong></a><div className="top-right"><span className="version">V0.1 / HISTORICAL REPLAY</span><a href="/docs" target="_blank" rel="noreferrer">API docs <span>↗</span></a></div></header>
    <main>
      <section className="hero"><div><span className="eyebrow"><i/> THE DECISION BEHIND THE LAP TIME</span><h1>Pit now.<br/><em>Or stay out?</em></h1><p>Replay the moment. Compare the trade-off.<br/>See exactly what the model knows.</p></div><div className="hero-track"><TrackMark/><span>OBSERVE → MODEL → QUESTION</span></div><div className="hero-meta"><span>PUBLIC RACE DATA</span><strong>{metadata?.year || '—'}<br/>{metadata?.location || 'Loading race'}</strong><p>One decision.<br/>Two possible timelines.</p></div></section>
      <div className="workspace-heading"><nav className="tabs" aria-label="Workspace">{[['replay','Strategy replay'],['evaluation','Evaluation'],['method','The method']].map(([key,label])=><button key={key} className={tab===key?'active':''} onClick={()=>setTab(key)}>{label}</button>)}</nav><span className="status"><i/>{metadata?'REAL HISTORICAL DATA':'LOCAL RESEARCH TOOL'}</span></div>
      {loading && <div className="empty panel" role="status">Loading cached races…</div>}
      {!loading && sessions.length===0 && <div className="empty panel"><h2>{error?'Could not load races':'Start with a real race.'}</h2><p>{error || 'No historical session is cached yet. Download one using the command in the README, then refresh this page.'}</p></div>}
      {sessions.length>0 && <>
      <div className="session-strip"><label htmlFor="session">RACE ARCHIVE</label><select id="session" value={session} onChange={e=>setSession(e.target.value)}>{sessions.map(s=><option key={s.key} value={s.key}>{s.year} / {s.event}</option>)}</select><span>{metadata?.date} <i>·</i> {metadata?.total_laps || '—'} laps <i>·</i> {metadata?.drivers.length || '—'} drivers</span></div>
      {tab==='replay' && <div className="workspace"><aside className="controls panel"><PanelHeading index="01" title="Set the decision"/>
        <form onSubmit={e=>{e.preventDefault();run()}}>
          <label htmlFor="driver">Driver</label><select id="driver" value={form.driver} onChange={e=>change('driver',e.target.value)}>{metadata?.drivers.map(d=><option key={d.code} value={d.code}>{d.code} / {d.team}</option>)}</select>
          <div className="label-value"><label htmlFor="lap">After completed lap</label><strong>{form.after_lap}<small> / {metadata?.total_laps}</small></strong></div><input id="lap" type="range" min="5" max={maxLap} value={Math.min(form.after_lap,maxLap)} onChange={e=>change('after_lap',+e.target.value)}/><p className="input-help">The race clock freezes here. Later laps stay out of training.</p>
          <label htmlFor="compound">Fresh target compound</label><select id="compound" value={form.target_compound} onChange={e=>change('target_compound',e.target.value)}>{['SOFT','MEDIUM','HARD'].map(c=><option key={c}>{c}</option>)}</select>
          <div className="input-pair"><div><label htmlFor="wait">Delay stop by</label><div className="number-unit"><input id="wait" type="number" min="1" max={Math.min(10,form.horizon-3)} value={form.wait_laps} onChange={e=>change('wait_laps',+e.target.value)}/><span>laps</span></div></div><div><label htmlFor="horizon">Compare next</label><div className="number-unit"><input id="horizon" type="number" min={form.wait_laps+3} max={Math.min(20,(metadata?.total_laps || 57)-form.after_lap)} value={form.horizon} onChange={e=>change('horizon',+e.target.value)}/><span>laps</span></div></div></div>
          <details className="advanced"><summary>Model assumptions</summary><label htmlFor="pitloss">Pit loss / seconds</label><input id="pitloss" type="number" min="5" max="60" step="0.5" value={form.pit_loss_s} onChange={e=>change('pit_loss_s',+e.target.value)}/><label htmlFor="warmup">First new-tyre lap warm-up / seconds</label><input id="warmup" type="number" min="0" max="5" step="0.1" value={form.warmup_s} onChange={e=>change('warmup_s',+e.target.value)}/><label htmlFor="fuel">Fuel pace effect / seconds per lap</label><input id="fuel" type="number" min="-0.12" max="0" step="0.01" value={form.fuel_effect} onChange={e=>change('fuel_effect',+e.target.value)}/><p className="input-help">Assumptions, not measurements. Each option pays the same pit loss and warm-up once; these cancel in the final gap.</p></details>
          <button className="run-button" disabled={busy || !metadata}>{busy?'Running comparison…':'Compare strategies'}<span>↗</span></button>
        </form><p className="control-footer">One stop per option. Equal horizon.<br/>Fresh target tyres assumed available.</p>
      </aside><div className="results" aria-busy={busy}>
        {error && <div className="error-box" role="alert"><strong>This decision needs another look.</strong><p>{error}</p></div>}
        {dirty && result && <div className="draft-notice" role="status">Inputs changed. Compare strategies to update the results below.</div>}
        {busy && !result && <div className="empty panel"><div className="spinner"/><h2>Freezing the race clock</h2><p>Fitting pace from observations available at this decision.</p></div>}
        {result && <>
        <section className="verdict panel"><div className="verdict-top"><span className="eyebrow">{request.driver} / AFTER LAP {request.after_lap}</span><span className="simulation-badge">SIMULATION</span></div><div className="verdict-main"><div><h2>{result.preferred==='pit_now'?'An earlier stop edges ahead.':result.preferred==='stay_out'?'Staying out edges ahead.':'The options are closely matched.'}</h2><p>Over the next {request.horizon} laps, under these assumptions.</p></div><strong className="advantage">{num(Math.abs(result.delta_s))}<small>seconds</small></strong></div><div className="verdict-bottom"><span>Current: <Compound name={result.state.compound}/> · {result.state.tyre_age} laps old</span><span>Switch to <Compound name={request.target_compound}/></span></div></section>
        <section className="panel timeline"><PanelHeading index="02" title="Two possible timelines" aside="SIMULATED CUMULATIVE GAP"/><DeltaChart result={result}/><div className="scenario-cards"><div><span className="scenario-label"><i/>PIT NOW</span><strong>{num(result.pit_now.total_s)}<small> sec</small></strong><p>Stop after lap {request.after_lap}</p></div><div><span className="scenario-label delayed"><i/>STAY {request.wait_laps} MORE LAPS</span><strong>{num(result.stay_out.total_s)}<small> sec</small></strong><p>Stop after lap {request.after_lap+request.wait_laps}</p></div></div><div className="range-note"><span>SENSITIVITY / 9 SCENARIOS</span><strong>{signed(range.min_delta_s)} to {signed(range.max_delta_s)} sec</strong><p>Delayed minus immediate stop. Old/new pace-age slopes varied independently. This range is not a confidence interval.</p></div></section>
        <section className="panel evidence"><PanelHeading index="03" title="What the model could see" aside="NO FUTURE LAPS IN TRAINING"/><div className="evidence-metrics"><Metric label="Observed laps / all cars" value={result.evidence.observed_laps}/><Metric label="Used for pace fitting" value={result.evidence.training_laps}/><Metric label="Quality / support exclusions" value={result.evidence.excluded_laps}/></div><div className="observed-heading"><h3>{request.driver} / observed clean pace</h3><span>Seconds per lap</span></div><PaceChart result={result}/><div className="compound-support">{Object.entries(result.evidence.compounds).map(([compound,data])=><div key={compound}><Compound name={compound}/><strong>{signed(data.pace_age_effect_s_per_lap)}<small> s / tyre lap</small></strong><span>{data.laps} laps · {data.adjacent_pairs} adjacent pairs</span></div>)}</div><details><summary>Source and snapshot fingerprint</summary><p>{metadata?.provider} · {result.event} · Historical finalized lap timing</p><p className="fingerprint">Observed snapshot: {result.evidence.snapshot_sha256}</p><p className="fingerprint">Dataset: {result.evidence.source_sha256}</p></details></section>
        <section className="panel limits"><PanelHeading index="04" title="Keep the result in perspective"/>{result.warnings.length>0 && <ul className="warnings">{result.warnings.map(s=><li key={s}>{s}</li>)}</ul>}<p>This estimates a driver-relative time trade-off. Traffic, overtaking, weather changes and future interruptions are outside the simulation. It does not predict a finishing position or establish the best whole-race strategy.</p><details><summary>All assumptions</summary><ul>{result.assumptions.map(s=><li key={s}>{s}</li>)}</ul></details><button className="text-button" onClick={exportResult}>Export this comparison <span>↓ JSON</span></button></section>
        </>}
      </div></div>}
      {tab==='evaluation' && <Evaluation report={report} busy={evalBusy} error={evalError} onRetry={score}/>}
      {tab==='method' && <Method/>}
      </>}
      <footer><span>PITWALL <i>/</i> Built by Rishi Raval</span><p>Independent educational project. Public historical data via <a href="https://openf1.org/" target="_blank" rel="noreferrer">OpenF1 ↗</a>. Not affiliated with Formula 1 or any team.</p></footer>
    </main>
  </div>
}

createRoot(document.getElementById('root')).render(<App/>);
