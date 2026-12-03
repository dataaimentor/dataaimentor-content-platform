const API = "/api";
let agents = [], tasks = [], events = [], activeAgent = null;
let activeAgentFilter = "All", activeTaskFilter = "All";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const titleCase = value => String(value || "").replaceAll("_"," ").replace(/\b\w/g,c=>c.toUpperCase());
const stamp = value => { if(!value)return "—"; const d=new Date(value); return Number.isNaN(d.getTime())?value:d.toLocaleString([],{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"}); };
const groupIcon = group => ({Research:"⌕",Strategy:"⌘",Creation:"✧",Distribution:"➤",Community:"◌",Analytics:"▥",Operations:"⚙",Quality:"✓"}[group]||"✳");
const groupColor = group => ({Research:"purple",Strategy:"blue",Creation:"pink",Distribution:"orange",Community:"green",Analytics:"green",Operations:"blue",Quality:"green"}[group]||"purple");
async function api(path,options={}) { const response=await fetch(API+path,{headers:{"Content-Type":"application/json",...(options.headers||{})},...options}); const body=await response.json().catch(()=>({})); if(!response.ok)throw new Error(body.detail||response.statusText||"Request failed"); return body; }
function showView(name) {
  document.querySelectorAll(".view").forEach(v=>v.classList.toggle("active",v.id==="view-"+name));
  document.querySelectorAll(".nav-item").forEach(v=>v.classList.toggle("active",v.dataset.view===name));
  $("crumb-current").textContent=titleCase(name);
  if(name==="tasks")renderAllTasks(); if(name==="events")renderAllEvents(); if(name==="workflow")renderWorkflow();
}
document.querySelectorAll("[data-view]").forEach(btn=>btn.addEventListener("click",()=>showView(btn.dataset.view)));
document.querySelectorAll("[data-goto]").forEach(btn=>btn.addEventListener("click",()=>showView(btn.dataset.goto)));
function renderStats(data){$("stat-agents").textContent=data.agents_total??"—";$("stat-completed").textContent=data.tasks_completed??"—";$("stat-active").textContent=data.tasks_active??"—";$("stat-attention").textContent=(data.tasks_failed||0)+(data.tasks_blocked||0)+(data.tasks_needs_review||0);$("nav-agent-count").textContent=data.agents_total??agents.length;}
function renderTeams(){
  const groups=[...new Set(agents.map(a=>a.group))];
  $("team-grid").innerHTML=groups.map(group=>{const rows=agents.filter(a=>a.group===group);return '<article class="team-card"><div class="team-head"><span class="team-icon">'+groupIcon(group)+'</span><span class="status COMPLETED">CONNECTED</span></div><h3>'+esc(group)+' team</h3><p>'+esc(rows[0]?.description||"Specialist agent group")+'</p><div class="team-foot"><span>'+rows.length+' agents</span><b>'+rows.filter(a=>a.enabled).length+' READY</b></div></article>';}).join("");
}
function agentCard(a){return '<article class="agent-card" data-agent="'+esc(a.name)+'"><div class="agent-card-top"><span class="agent-icon '+groupColor(a.group)+'">'+groupIcon(a.group)+'</span><span class="ready">● '+(a.enabled?"READY":"DISABLED")+'</span></div><h3>'+esc(titleCase(a.name))+'</h3><p>'+esc(a.description)+'</p><div class="agent-meta"><span class="kind">'+esc(a.group)+'</span><span>'+esc(a.provider+' · '+a.model_id)+'</span></div></article>';}
function renderDirectory(){
  const query=($("agent-search").value||"").toLowerCase(),groups=["All",...new Set(agents.map(a=>a.group))];
  $("agent-filters").innerHTML=groups.map(g=>'<button class="filter '+(g===activeAgentFilter?"active":"")+'" data-filter="'+esc(g)+'">'+esc(g==="All"?"All agents":g)+'</button>').join("");
  document.querySelectorAll("[data-filter]").forEach(btn=>btn.addEventListener("click",()=>{activeAgentFilter=btn.dataset.filter;renderDirectory();}));
  const filtered=agents.filter(a=>(activeAgentFilter==="All"||a.group===activeAgentFilter)&&(a.name+" "+a.description+" "+a.group).toLowerCase().includes(query));
  $("agent-result-count").textContent=filtered.length+" agents";
  $("agent-directory").innerHTML=filtered.map(agentCard).join("")||'<div class="empty">No agents match this search.</div>';
  document.querySelectorAll(".agent-card").forEach(card=>card.addEventListener("click",()=>openAgent(agents.find(a=>a.name===card.dataset.agent))));
}
function taskTable(rows){
  if(!rows.length)return '<div class="empty">No task executions yet. Run an agent to create the first task.</div>';
  return '<table class="data-table"><thead><tr><th>AGENT / TASK</th><th>STATUS</th><th>ATTEMPTS</th><th>UPDATED</th><th>TASK ID</th></tr></thead><tbody>'+rows.map(t=>'<tr><td><b>'+esc(titleCase(t.agent_name))+'</b><br><span class="mono">'+esc(t.task_type)+'</span></td><td><span class="status '+esc(t.status)+'">'+esc(t.status)+'</span></td><td>'+(t.attempt_count??0)+'/'+(t.max_retries??0)+'</td><td>'+esc(stamp(t.updated_at))+'</td><td class="mono">'+esc(t.task_id)+'</td></tr>').join("")+'</tbody></table>';
}
function renderRecentTasks(){$("recent-tasks").innerHTML=taskTable(tasks.slice(0,5));}
function renderAllTasks(){const filtered=activeTaskFilter==="All"?tasks:tasks.filter(t=>t.status===activeTaskFilter);$("all-tasks").innerHTML=taskTable(filtered);}
function eventList(rows){
  if(!rows.length)return '<div class="empty">No system events recorded yet.</div>';
  return rows.map(e=>'<div class="event-item"><div class="event-mark">✳</div><div class="event-copy"><b>'+esc(titleCase(e.event_type))+'</b><p>'+esc(e.source||"system")+' · '+esc(JSON.stringify(e.details||{}).slice(0,160))+'</p><small>'+esc(stamp(e.timestamp))+'</small></div></div>').join("");
}
function renderRecentEvents(){$("recent-events").innerHTML=eventList(events.slice(0,5));}
function renderAllEvents(){$("all-events").innerHTML=eventList(events);}
function renderWorkflow(){
  const groups=["Research","Strategy","Creation","Distribution","Community","Analytics","Quality","Operations"].filter(g=>agents.some(a=>a.group===g));
  $("workflow-board").innerHTML='<div class="workflow-columns">'+groups.map(group=>'<div class="workflow-group"><div class="group-title">'+groupIcon(group)+' &nbsp; '+esc(group.toUpperCase())+'</div>'+agents.filter(a=>a.group===group).map(a=>'<button class="workflow-node" data-agent="'+esc(a.name)+'"><span class="node-icon">'+groupIcon(group)+'</span><span><b>'+esc(titleCase(a.name))+'</b><small>'+esc(a.provider+' · '+a.model_id)+'</small></span><i class="node-dot"></i></button>').join("")+'</div>').join("")+'</div>';
  document.querySelectorAll(".workflow-node").forEach(node=>node.addEventListener("click",()=>openAgent(agents.find(a=>a.name===node.dataset.agent))));
}
function openAgent(agent){
  if(!agent)return;activeAgent=agent;$("modal-title").textContent=titleCase(agent.name);$("modal-description").textContent=agent.description;$("modal-icon").textContent=groupIcon(agent.group);
  let sample={task:"Run "+agent.name+" for Data AI Mentor",context:{brand:"Data AI Mentor",audience:"Data engineers and AI practitioners"}};
  if(agent.name==="research_agent")sample={topic:"Practical agentic AI workflows for data engineering",category:"AI Engineering"};
  if(agent.name==="content_strategy_agent")sample={brief:{topic:"Practical agentic AI workflows",category:"AI Engineering",difficulty:"intermediate",learning_objective:"Explain practical agent orchestration patterns",official_references:[]}};
  if(agent.name==="technical_qa_agent")sample={format:"reel",content:{topic:"Practical agentic AI workflows",script:"Explain orchestration, tools, state and evaluation."}};
  if(agent.name==="reliability_agent")sample={health_summary:{}};
  $("agent-payload").value=JSON.stringify(sample,null,2);$("run-result").hidden=true;$("run-agent-btn").disabled=!agent.enabled;$("run-agent-btn").textContent=agent.enabled?"▶ Run agent":"Agent disabled";$("agent-modal").classList.add("open");$("agent-modal").setAttribute("aria-hidden","false");
}
function closeModal(){$("agent-modal").classList.remove("open");$("agent-modal").setAttribute("aria-hidden","true");}
$("modal-close").addEventListener("click",closeModal);$("modal-cancel").addEventListener("click",closeModal);$("agent-modal").addEventListener("click",e=>{if(e.target===$("agent-modal"))closeModal();});
$("run-agent-btn").addEventListener("click",async()=>{
  if(!activeAgent)return;let payload;try{payload=JSON.parse($("agent-payload").value);}catch(e){$("run-result").hidden=false;$("run-result").textContent="Invalid JSON: "+e.message;return;}
  $("run-agent-btn").disabled=true;$("run-agent-btn").textContent="Running…";
  try{const result=await api("/agents/"+encodeURIComponent(activeAgent.name)+"/run",{method:"POST",body:JSON.stringify({payload})});$("run-result").hidden=false;$("run-result").textContent=JSON.stringify(result,null,2);await loadData();}
  catch(e){$("run-result").hidden=false;$("run-result").textContent="Execution error: "+e.message;}
  finally{$("run-agent-btn").disabled=false;$("run-agent-btn").textContent="▶ Run again";}
});
async function loadData(){
  try{
    const [health,overview,agentData,taskData,eventData]=await Promise.all([api("/health"),api("/overview"),api("/agents"),api("/tasks?limit=100"),api("/events?limit=100")]);
    $("system-status").textContent=health.agents_loaded+" agent processes loaded";agents=agentData.agents||[];tasks=taskData.tasks||[];events=eventData.events||[];
    renderStats(overview);renderTeams();renderDirectory();renderRecentTasks();renderRecentEvents();
    if($("view-workflow").classList.contains("active"))renderWorkflow();if($("view-tasks").classList.contains("active"))renderAllTasks();if($("view-events").classList.contains("active"))renderAllEvents();
  }catch(error){$("system-status").textContent="Backend unavailable";$("team-grid").innerHTML='<div class="empty">Could not reach the backend: '+esc(error.message)+'</div>';}
}
$("agent-search").addEventListener("input",renderDirectory);$("refresh-btn").addEventListener("click",loadData);$("tasks-refresh").addEventListener("click",loadData);$("events-refresh").addEventListener("click",loadData);
document.querySelectorAll("[data-task-filter]").forEach(btn=>btn.addEventListener("click",()=>{activeTaskFilter=btn.dataset.taskFilter;document.querySelectorAll("[data-task-filter]").forEach(b=>b.classList.toggle("active",b===btn));renderAllTasks();}));
loadData();setInterval(loadData,15000);
