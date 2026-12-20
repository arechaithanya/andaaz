"use strict";
const app = document.querySelector("#app");
const $ = (s, root=document) => root.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const size = n => n < 1024*1024 ? (n/1024).toFixed(1)+" KB" : (n/1024/1024).toFixed(1)+" MB";
let routeVersion = 0, previewURL, timer, config = {max_upload_mb:100, local_transcription:false};
function show(id){app.replaceChildren(document.querySelector("#"+id).content.cloneNode(true));}
function toast(message){const t=$("#toast");t.textContent=message;t.classList.add("show");clearTimeout(timer);timer=setTimeout(()=>t.classList.remove("show"),4000);}
async function api(url, options={}) {
  const response=await fetch(url,options);
  if(!response.ok){let msg;try{const body=await response.json();msg=typeof body.detail==="string"?body.detail:JSON.stringify(body.detail);}catch{}throw new Error(msg||"Request failed ("+response.status+").");}
  if(response.status===204)return null;
  return response.json();
}
const json = (method,body) => ({method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
function loading(){app.innerHTML='<section class="wrap page"><p>Loading…</p></section>'}
function errorPage(error){app.innerHTML='<section class="wrap page"><h1>Something went wrong.</h1><p class="error">'+esc(error.message)+'</p><a class="button secondary" href="#home">Return home</a></section>';}
async function route(){
  const version=++routeVersion;
  if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}
  const [page,id,extra]=location.hash.slice(1).split("/");
  document.querySelectorAll("[data-nav]").forEach(a=>a.classList.toggle("active",a.dataset.nav===(page||"home")));
  window.scrollTo(0,0);
  try {
    if(page==="upload"){show("upload");initUpload(version);}
    else if(page==="processing"&&id){show("processing");poll(id,extra||"demo",version);}
    else if(page==="cookbook"){show("cookbook");await cookbook(version);}
    else if(page==="recipe"&&id){loading();const recipe=await api("/api/recipes/"+encodeURIComponent(id));if(version===routeVersion)renderRecipe(recipe,extra==="edit");}
    else show("home");
  }catch(e){if(version===routeVersion)errorPage(e);}
}
function initUpload(version){
  let file=null;
  const input=$("#file"), drop=$("#drop"), form=$("#upload-form"), error=$("#upload-error"), mode=$("#mode");
  const modeNote=()=>{$("#mode-note").textContent=mode.value==="aws"?"Sends audio to Amazon S3 and Transcribe. AWS charges may apply. Original language only.":mode.value==="demo"?"Demo uses a fixed sample recipe. It does not interpret your recording.":config.local_transcription?"Local speech transcription is available. Review and structure the transcript manually; no semantic AI extractor is configured.":"Faster-Whisper is not installed or could not be detected. Demo mode works without it.";};
  api("/api/config").then(c=>{if(version!==routeVersion)return;config=c;
    if(c.amazon_transcribe) mode.add(new Option("Amazon Transcribe (AWS)","aws"));
    $("#max-size").textContent=c.max_upload_mb;modeNote();}).catch(()=>{if(version===routeVersion)error.textContent="Could not reach the backend. Start the FastAPI server before uploading.";});
  mode.addEventListener("change",modeNote);
  function choose(f){
    error.textContent="";
    if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}
    file=null;$("#preview").replaceChildren();
    if(!f)return;
    if(!/\.(wav|mp3|m4a|aac|ogg|flac|mp4|mov|avi|mkv|webm)$/i.test(f.name)){error.textContent="Select a supported audio or video file.";return;}
    if(f.size===0||f.size>config.max_upload_mb*1024*1024){error.textContent="The file is empty or exceeds the upload limit.";return;}
    file=f;previewURL=URL.createObjectURL(f);
    $("#preview").innerHTML='<div class="file-row"><div><strong>'+esc(f.name)+'</strong><small>'+size(f.size)+'</small></div><button class="text-btn" type="button" id="remove-file">Remove</button></div>';
    const media=document.createElement(f.type.startsWith("video/")||/\.(mp4|mov|avi|mkv)$/i.test(f.name)?"video":"audio");media.controls=true;media.src=previewURL;media.preload="metadata";$("#preview").append(media);
    $("#remove-file").onclick=()=>{input.value="";choose(null);};
  }
  input.onchange=()=>choose(input.files[0]);
  for(const ev of ["dragenter","dragover"])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add("drag");});
  for(const ev of ["dragleave","drop"])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove("drag");});
  drop.addEventListener("drop",e=>{input.value="";choose(e.dataTransfer.files[0]);});
  form.onsubmit=async e=>{
    e.preventDefault();error.textContent="";
    if(!file){error.textContent="Choose a recording first.";return;}
    const button=$("button[type=submit]",form);button.disabled=true;button.textContent="Uploading recording…";
    const data=new FormData();data.append("file",file);data.append("dish",$("#dish").value);data.append("description",$("#description").value);data.append("language",$("#language").value);
    const selected=mode.value;
    try{
      const result=await new Promise((resolve,reject)=>{
        const xhr=new XMLHttpRequest();xhr.open("POST","/api/upload");
        xhr.upload.onprogress=p=>{if(p.lengthComputable)button.textContent="Uploading "+Math.round(p.loaded/p.total*100)+"%…";};
        xhr.onload=()=>{try{const body=JSON.parse(xhr.responseText);xhr.status>=200&&xhr.status<300?resolve(body):reject(new Error(typeof body.detail==="string"?body.detail:"Upload failed."));}catch{reject(new Error("Invalid server response."));}};
        xhr.onerror=()=>reject(new Error("Network error while uploading."));xhr.send(data);
      });
      if(version!==routeVersion)return;
      location.hash="processing/"+result.recording_id+"/"+selected;
      try{await api("/api/process/"+result.recording_id,json("POST",{mode:selected}));}
      catch(e){toast(e.message);}
    }catch(e){error.textContent=e.message;button.disabled=false;button.textContent="Start processing →";}
  };
}
const stages=["Uploading recording","Sampling video frames","Extracting audio","Transcribing speech","Reviewing available media","Structuring recipe","Preparing final recipe"];
async function poll(id,mode,version){
  const url="/api/status/"+encodeURIComponent(id);
  const retry=async selected=>{
    $("#retry-actions").hidden=true;$("#process-error").textContent="";
    try{await api("/api/process/"+encodeURIComponent(id),json("POST",{mode:selected}));}
    catch(e){$("#process-error").textContent=e.message;$("#retry-actions").hidden=false;return;}
    poll(id,selected,version);
  };
  $("#retry").onclick=()=>retry(mode);
  $("#demo-retry").onclick=()=>retry("demo");
  let uploads=0;
  while(version===routeVersion){
    try{
      const s=await api(url);if(version!==routeVersion)return;
      $("#process-note").textContent=s.mode==="aws"?"Amazon Transcribe: "+(s.transcription_job?.status||"Preparing media"):s.mode==="local"?"Local transcription and manual review; stages reflect actual pipeline execution.":"Demo processing: the result will be a labeled sample, not actual recipe analysis.";
      $("#progress").value=s.state==="complete"?7:Math.max(1,s.stage-1);
      const labels=stages.slice();
      if(s.kind==="audio") labels[1]="Audio input (no frames)";
      else if(s.stage>2) labels[1]=s.frame_count+" video frames sampled";
      if(s.mode==="demo"){
        labels[2]="Audio extraction skipped in demo";
        labels[3]="Loading sample transcript";
      }else if(s.kind==="audio") labels[2]="Using original audio";
      $("#stage-list").innerHTML=labels.map((name,i)=>'<li class="'+(s.state==="complete"||i+1<s.stage?"done":i+1===s.stage?"current":"")+'"><span>'+(s.state==="complete"||i+1<s.stage?"✓":i+1)+'</span>'+esc(name)+(i+1===s.stage&&s.state==="processing"?" · in progress":"")+'</li>').join("");
      if(s.state==="complete"){location.hash="recipe/"+s.recipe_id;return;}
      if(s.state==="error"||s.state==="deleted"||(s.state==="uploaded"&&++uploads>3)){ $("#process-error").textContent=s.error||"Processing has not started or this recipe was deleted.";$("#retry-actions").hidden=false;return;}
    }catch(e){if(version!==routeVersion)return;$("#process-error").textContent=e.message;$("#retry-actions").hidden=false;return;}
    await new Promise(r=>setTimeout(r,900));
  }
}
async function cookbook(version){
  const list=await api("/api/recipes");if(version!==routeVersion)return;
  const categories=[...new Set(list.map(r=>r.category).filter(Boolean))].sort();
  $("#category").insertAdjacentHTML("beforeend",categories.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join(""));
  const render=()=>{
    const q=$("#search").value.toLowerCase(),cat=$("#category").value;
    const filtered=list.filter(r=>(!cat||r.category===cat)&&[r.recipe_name,...r.ingredients.map(i=>i.name)].join(" ").toLowerCase().includes(q));
    $("#recipe-list").innerHTML=filtered.length?filtered.map(r=>'<article class="recipe-card"><a href="#recipe/'+esc(r.id)+'"><div class="card-art" aria-hidden="true">✳</div></a><div class="card-body"><span class="badge">'+esc(r.category)+(r.mode==="demo"?" · Demo":"")+'</span><h3><a href="#recipe/'+esc(r.id)+'">'+esc(r.recipe_name)+'</a></h3><p class="meta">'+esc(new Date(r.created_at).toLocaleDateString())+'</p><div class="card-actions"><a class="button secondary small" href="#recipe/'+esc(r.id)+'">Open recipe →</a><button class="text-btn" data-delete="'+esc(r.id)+'">Delete</button></div></div></article>').join(""):'<div class="empty"><h3>'+ (list.length?"No matching recipes":"Your cookbook is waiting.")+'</h3><p>'+(list.length?"Try another search or category.":"Preserve a recording to start your family collection.")+'</p>'+(!list.length?'<a class="button primary" href="#upload">Preserve a recipe</a>':'')+'</div>';
    document.querySelectorAll("[data-delete]").forEach(button=>button.onclick=async()=>{
      if(!confirm("Delete this recipe from your cookbook? The original recording remains in storage."))return;
      try{await api("/api/recipes/"+button.dataset.delete,{method:"DELETE"});list.splice(list.findIndex(r=>r.id===button.dataset.delete),1);render();toast("Recipe deleted.");}catch(e){toast(e.message);}
    });
  };
  $("#search").oninput=render;$("#category").onchange=render;render();
}
function listBlock(title,values,ordered=false){
  const tag=ordered?"ol":"ul";
  return '<section class="panel"><h2>'+esc(title)+'</h2>'+(values.length?'<'+tag+' class="method">'+values.map(x=>'<li>'+esc(x)+'</li>').join("")+'</'+tag+'>':'<p>Not recorded.</p>')+'</section>';
}
function transcriptPanel(r){
  const lines = items => (items||[]).map(s=>'<div class="segment"><time>'+esc(s.start)+'s – '+esc(s.end)+'s</time>'+(s.speaker?esc(s.speaker)+" ":"")+esc(s.text)+'</div>').join("");
  const original = '<p class="meta">'+(r.mode==="demo"?"Sample transcript":"Transcribed speech · "+esc(r.language))+'</p><p class="transcript">'+esc(r.original_transcript||"Not available.")+'</p>'+lines(r.segments);
  if(!r.english_transcript || r.mode==="demo")return '<section class="panel"><h2>Original transcript</h2>'+original+'</section>';
  return '<section class="panel"><h2>English transcript</h2><p class="meta">Automatically translated from speech. Cooking times, measurements and ingredient names may be mistranslated; verify against the recording.</p><p class="transcript">'+esc(r.english_transcript)+'</p>'+lines(r.english_segments)+'<details><summary>Show original-language transcript</summary>'+original+'</details></section>';
}
function renderRecipe(r,edit=false){
  if(edit){renderEdit(r);return;}
  const id=esc(r.id), rec=r.recording;
  app.innerHTML='<section class="wrap page"><a class="back" href="#cookbook">← Back to cookbook</a><span class="eyebrow">'+(r.saved?"SAVED FAMILY RECIPE":"REVIEW YOUR RECIPE")+'</span><h1>'+esc(r.recipe_name)+'</h1><p class="lead">'+esc(r.description)+'</p>'+
    (r.mode==="demo"?'<div class="notice warning"><strong>Demonstration recipe.</strong> This sample is not extracted from your recording.</div>':'<div class="notice warning"><strong>Manual review required.</strong> Transcription requires manual recipe entry.</div>')+
    '<div class="actions"><button id="save-recipe" class="button primary" '+(r.saved?'disabled':'')+'>'+(r.saved?"Saved to cookbook ✓":"Save recipe")+'</button><a class="button secondary" href="#recipe/'+id+'/edit">Edit recipe</a><a class="button secondary" href="/api/recipes/'+id+'/pdf">Download PDF ↓</a><a href="#cookbook" class="text-btn">Back to cookbook</a></div>'+
    '<div class="facts">'+[["Preparation",r.preparation_time],["Cooking",r.cooking_time],["Servings",r.servings],["Category",r.category]].map(([label,value])=>'<div><small>'+label+'</small><strong>'+esc(value||"Unknown")+'</strong></div>').join("")+'</div>'+
    '<div class="recipe-layout"><div><section class="panel"><h2>Ingredients</h2>'+(!r.ingredients.length?'<p>No ingredients recorded. Add them during review.</p>':'<ul class="ingredients">'+r.ingredients.map(i=>'<li><div>'+esc(i.name)+'<small>'+esc(i.source)+' · '+esc(i.confidence)+' confidence</small></div><strong class="'+(!i.quantity||i.confidence==="low"?"unknown":"")+'">'+esc(i.quantity?[i.quantity,i.unit].filter(Boolean).join(" "):"⚠ Unknown")+'</strong></li>').join("")+'</ul>')+'</section>'+listBlock("Needs review",r.uncertainties)+
    '<section class="panel"><h2>Original recording</h2>'+(rec?'<p><strong>'+esc(rec.filename)+'</strong></p><p>'+esc(rec.kind)+' · '+size(rec.size)+' · '+esc(rec.language)+'</p><p>'+esc(rec.dish)+'</p><p>'+esc(rec.description)+'</p><p>'+rec.frames.length+' sampled video frames</p>':'<p>Unavailable.</p>')+'</section></div>'+
    '<div>'+listBlock("Method",r.instructions,true)+listBlock("Tips",r.tips)+listBlock("Observations",r.observations)+listBlock("Family variations",r.variations)+transcriptPanel(r)+'</div></div></section>';
  $("#save-recipe").onclick=async()=>{const b=$("#save-recipe");b.disabled=true;try{const saved=await api("/api/recipes/"+r.id+"/save",{method:"POST"});renderRecipe(saved);toast("Saved to your cookbook.");}catch(e){b.disabled=false;toast(e.message);}};
}
function renderEdit(r){
  const fields=[["recipe_name","Recipe name"],["description","Description"],["category","Category"],["preparation_time","Preparation time"],["cooking_time","Cooking time"],["servings","Servings"]];
  const arrays=[["instructions","Method"],["tips","Tips"],["observations","Observations"],["variations","Family variations"],["uncertainties","Uncertainties"]];
  app.innerHTML='<section class="wrap page"><a class="back" href="#recipe/'+esc(r.id)+'">← Back to recipe</a><h1>Edit your recipe.</h1><p class="lead">Leave unknown measurements blank instead of guessing.</p><form id="edit-form" class="details-form"><section class="panel"><h2>Recipe details</h2>'+fields.map(([k,label])=>'<label>'+label+'<input id="e-'+k+'" value="'+esc(r[k])+'" '+(k==="recipe_name"?"required maxlength=200":"")+'></label>').join("")+'</section><section class="panel"><h2>Ingredients</h2><div id="ingredient-rows"></div><button class="button secondary small" type="button" id="add-ingredient">+ Add ingredient</button></section><section class="panel"><h2>Instructions and notes</h2>'+arrays.map(([k,label])=>'<label>'+label+' <small>One item per line</small><textarea id="e-'+k+'">'+esc(r[k].join("\n"))+'</textarea></label>').join("")+'</section><section class="panel"><h2>Transcript (read-only)</h2><p class="transcript">'+esc(r.english_transcript||r.original_transcript)+'</p></section><p class="error" id="edit-error"></p><div class="actions"><button class="button primary" type="submit">Save changes</button><a class="button secondary" href="#recipe/'+esc(r.id)+'">Cancel</a></div></form></section>';
  const rows=$("#ingredient-rows");
  function add(i={}){
    const row=document.createElement("div");row.className="edit-row";row.dataset.original=JSON.stringify(i);
    row.innerHTML='<label>Name<input required class="iname" value="'+esc(i.name)+'"></label><label>Quantity<input class="iquantity" value="'+esc(i.quantity)+'" placeholder="Unknown"></label><label>Unit<input class="iunit" value="'+esc(i.unit)+'"></label><label>Confidence<select class="iconf">'+["low","medium","high"].map(v=>'<option '+(v===(i.confidence||"low")?"selected":"")+'>'+v+'</option>').join("")+'</select></label><button type="button" class="text-btn" aria-label="Remove ingredient">Remove</button>';
    $("button",row).onclick=()=>row.remove();rows.append(row);
  }
  r.ingredients.forEach(add);$("#add-ingredient").onclick=()=>add();
  $("#edit-form").onsubmit=async e=>{
    e.preventDefault();const data={};
    fields.forEach(([k])=>data[k]=$("#e-"+k).value.trim()||(k==="recipe_name"||k==="description"||k==="category"?"":null));
    arrays.forEach(([k])=>data[k]=$("#e-"+k).value.split("\n").map(x=>x.trim()).filter(Boolean));
    data.ingredients=[...rows.children].map(row=>{const original=JSON.parse(row.dataset.original);const item={name:$(".iname",row).value.trim(),quantity:$(".iquantity",row).value.trim()||null,unit:$(".iunit",row).value.trim()||null,confidence:$(".iconf",row).value};item.source=["name","quantity","unit","confidence"].every(k=>item[k]===original[k])?original.source:"user";return item;});
    for(const k of ["mode","original_transcript","segments","language","english_transcript","english_segments"])data[k]=r[k];
    try{await api("/api/recipes/"+r.id,json("PUT",data));location.hash="recipe/"+r.id;toast("Recipe changes saved.");}catch(e){$("#edit-error").textContent=e.message;}
  };
}
window.addEventListener("hashchange",route);route();
