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
    else {
      show("home");
      if(page==="how") $("#guide").scrollIntoView();
      try {
        const list=await api("/api/recipes");
        if(version!==routeVersion||!list.length)return;
        $("#recent").innerHTML=list.slice(0,3).map(r=>card(r,false)).join("");
        $(".shelf").hidden=false;
      } catch {
        if(version===routeVersion)toast("Recent recipes unavailable. Check your server connection.");
      }
    }
  }catch(e){if(version===routeVersion)errorPage(e);}
}
function initUpload(version){
  let file=null;
  const input=$("#file"), drop=$("#drop"), form=$("#upload-form"), error=$("#upload-error"), mode=$("#mode");
  const modeNote=()=>{$("#mode-note").textContent=mode.value==="aws"?"Sends audio to Amazon S3 and Transcribe. AWS charges may apply. Original language only.":mode.value==="demo"?"Demo uses a fixed sample recipe. It does not interpret your recording.":config.local_transcription?(config.recipe_provider==="ollama"?"Local transcription with Ollama recipe analysis and offline fallback. ":"Local transcription with rule-based recipe extraction. ")+"Choose Telugu for Telugu recordings.":"Faster-Whisper is not installed or could not be detected. Demo mode works without it.";};
  drop.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();input.click();}};
  const submit=$("button[type=submit]",form);
  api("/api/config").then(c=>{if(version!==routeVersion)return;config=c;
    $("#storage-note").textContent=c.storage==="s3"?"Storage • Uploads go to Amazon S3 in every mode, including demo.":"Storage • Saved on this server.";
    if(c.local_transcription) mode.value="local";
    if(file)choose(file);
    submit.disabled=false;
    if(c.amazon_transcribe) mode.add(new Option("Amazon Transcribe (AWS)","aws"));
    $("#max-size").textContent=c.max_upload_mb;modeNote();}).catch(()=>{if(version===routeVersion)error.textContent="Could not reach the backend. Start the FastAPI server before uploading.";});
  mode.addEventListener("change",modeNote);
  function choose(f){
    error.textContent="";
    if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null;}
    file=null;$("#preview").replaceChildren();
    if(!f)return;
    if(!/\.(wav|mp3|m4a|aac|ogg|flac|mp4|mov|avi|mkv|webm)$/i.test(f.name)){error.textContent="Select a supported audio or video file.";return;}
    if(!f.size){error.textContent="This file is empty. Choose another recording.";return;}
    if(f.size>config.max_upload_mb*1024*1024){error.textContent="Choose a recording no larger than "+config.max_upload_mb+" MB.";return;}
    if(f.type&&!/^(audio\/|video\/|application\/(ogg|octet-stream)$)/i.test(f.type)){error.textContent="The file type does not match a recording.";return;}
    file=f;previewURL=URL.createObjectURL(f);
    $("#preview").innerHTML='<div class="file-row"><div><strong>'+esc(f.name)+'</strong><small>'+size(f.size)+'</small></div><button class="text-btn" type="button" id="remove-file">Remove</button></div>';
    const media=document.createElement(f.type.startsWith("video/")||/\.(mp4|mov|avi|mkv)$/i.test(f.name)?"video":"audio");media.controls=true;media.src=previewURL;media.preload="metadata";$("#preview").append(media);
    $("#remove-file").onclick=()=>{input.value="";choose(null);};
  }
  input.onchange=()=>{choose(input.files[0]);input.value="";};
  for(const ev of ["dragenter","dragover"])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add("drag");});
  for(const ev of ["dragleave","drop"])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove("drag");});
  drop.addEventListener("drop",e=>{if(input.disabled)return;input.value="";choose(e.dataTransfer.files[0]);});
  form.onsubmit=async e=>{
    e.preventDefault();error.textContent="";
    if(submit.disabled)return;
    if(!file){error.textContent="Choose a recording first.";return;}
    const button=$("button[type=submit]",form);button.disabled=true;button.textContent="Uploading recording…";
    const data=new FormData();data.append("file",file);data.append("dish",$("#dish").value);data.append("description",$("#description").value);data.append("language",$("#language").value);
    const selected=mode.value;
    for(const field of form.elements)field.disabled=true;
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
    }catch(e){for(const field of form.elements)field.disabled=false;error.textContent=e.message;button.disabled=false;button.textContent="Start processing →";}
  };
}
const stages=["Uploading recording","Extracting audio","Transcribing speech","Matching frames to speech","Reviewing available media","Structuring recipe","Preparing final recipe"];
async function poll(id,mode,version){
  const url="/api/status/"+encodeURIComponent(id);
  if(version!==routeVersion)return;
  $("#retry-actions").hidden=true;
  $("#process-error").textContent="";
  $("#retry").textContent="Retry processing";
  const retry=async selected=>{
    $("#retry-actions").hidden=true;$("#process-error").textContent="";
    try{await api("/api/process/"+encodeURIComponent(id),json("POST",{mode:selected}));}
    catch(e){if(version!==routeVersion)return;$("#process-error").textContent=e.message;$("#retry-actions").hidden=false;return;}
    poll(id,selected,version);
  };
  $("#retry").onclick=()=>retry(mode);
  $("#demo-retry").onclick=()=>retry("demo");
  let uploads=0;
  $("#demo-retry").hidden=mode==="demo";
  while(version===routeVersion){
    try{
      const s=await api(url);if(version!==routeVersion)return;
      if(s.state!=="uploaded")mode=s.mode;
      $("#process-note").textContent=mode==="aws"?"Amazon Transcribe: "+(s.transcription_job?.status||"Preparing media"):mode==="local"?"Processing locally. Longer recordings can take several minutes.":"Demo processing: the result will be a labeled sample, not actual recipe analysis.";
      $("#progress").value=s.state==="complete"?7:Math.max(1,s.stage-1);
      const labels=stages.slice();
      labels[0]=s.state==="uploaded"?"Upload received · waiting to start":"Recording uploaded";
      if(s.kind==="audio") labels[3]="Audio input (no frames)";
      else if(s.stage>4) labels[3]=s.frame_count+" video frames sampled";
      if(mode==="demo"){
        labels[1]="Audio extraction skipped in demo";
        labels[2]="Loading sample transcript";
      }else if(s.kind==="audio") labels[1]="Using original audio";
      $("#stage-list").innerHTML=labels.map((name,i)=>'<li class="'+(s.state==="complete"||i+1<s.stage?"done":i+1===s.stage?"current":"")+'"><span>'+(s.state==="complete"||i+1<s.stage?"✓":i+1)+'</span>'+esc(name)+(i+1===s.stage&&s.state==="processing"?" · in progress":"")+'</li>').join("");
      if(s.state==="complete"){location.hash="recipe/"+s.recipe_id;return;}
      if(s.state==="error"||s.state==="deleted"||(s.state==="uploaded"&&++uploads>3)){ $("#process-error").textContent=s.error||"Processing has not started or this recipe was deleted.";$("#retry-actions").hidden=false;return;}
    }catch(e){
      if(version!==routeVersion)return;
      $("#process-error").textContent="Unable to check progress. "+e.message;
      $("#retry-actions").hidden=false;
      $("#demo-retry").hidden=true;
      $("#retry").textContent="Check status again";
      $("#retry").onclick=()=>poll(id,mode,version);
      return;
    }
    await new Promise(r=>setTimeout(r,900));
  }
}
function reviewGroup(r){
  return r.mode==="demo"?"demo":r.quality==="High confidence"?"high":"review";
}
function card(r,canDelete=true){
  const id=encodeURIComponent(r.id);
  const status=r.mode==="demo"?"Demo sample":r.quality||"Needs review";
  const art=r.recording?.kind==="video"?1:r.recording?.kind==="audio"?0:2;
  return '<article class="recipe-card"><a href="#recipe/'+id+'">'+
    '<div class="card-art"><span class="painting art'+art+'" aria-hidden="true"></span></div>'+
    '<div class="card-body"><span class="badge">'+esc(r.category||"Family recipes")+'</span>'+
    '<h3>'+esc(r.recipe_name)+'</h3><p>'+esc(status)+'</p>'+
    '<p class="meta">'+esc([r.ingredients.length+" ingredients",r.cooking_time,new Date(r.created_at).toLocaleDateString()].filter(Boolean).join(" · "))+'</p></div></a>'+
    '<div class="card-actions"><a class="text-btn" href="#recipe/'+id+'">Open recipe →</a>'+
    (canDelete?'<button class="text-btn" data-delete="'+esc(r.id)+'">Delete</button>':'')+'</div></article>';
}
async function cookbook(version){
  const list=await api("/api/recipes");if(version!==routeVersion)return;
  const categories=[...new Set(list.map(r=>r.category).filter(Boolean))].sort();
  $("#category").insertAdjacentHTML("beforeend",categories.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join(""));
  const render=()=>{
    const q=$("#search").value.toLowerCase(),cat=$("#category").value;
    const review=$("#review").value;
    const filtered=list.filter(r=>(!review||reviewGroup(r)===review)&&(!cat||r.category===cat)&&[r.recipe_name,...r.ingredients.map(i=>i.name)].join(" ").toLowerCase().includes(q));
    $("#recipe-list").innerHTML=filtered.length?filtered.map(r=>card(r)).join(""):'<div class="empty"><h3>'+ (list.length?"No matching recipes":"Your cookbook is waiting.")+'</h3><p>'+(list.length?"Try another search or category.":"Preserve a recording to start your family collection.")+'</p>'+(!list.length?'<a class="button primary" href="#upload">Preserve a recipe</a>':'')+'</div>';
    document.querySelectorAll("[data-delete]").forEach(button=>button.onclick=async()=>{
      if(!confirm("Delete this recipe from your cookbook? The original recording remains in storage."))return;
      try{await api("/api/recipes/"+button.dataset.delete,{method:"DELETE"});list.splice(list.findIndex(r=>r.id===button.dataset.delete),1);render();toast("Recipe deleted.");}catch(e){toast(e.message);}
    });
  };
  $("#search").oninput=render;$("#category").onchange=render;$("#review").onchange=render;render();
}
function listBlock(title,values,ordered=false,recipe=null){
  function citations(step){
    if(!recipe || (recipe.mode==="aws" && !recipe.language.startsWith("hi")))return "";
    return (recipe.step_evidence?.[step]||[]).map(index=>{
      const s=recipe.segments[index];
      return s?'<button class="text-btn evidence" data-source="'+Number(index)+'">'+esc(s.start)+'s</button>':"";
    }).join(" ");
  }
  if(!values.length&&!ordered)return "";
  const tag=ordered?"ol":"ul";
  return '<section class="panel"><h2>'+esc(title)+'</h2>'+(values.length?'<'+tag+' class="method">'+values.map(x=>'<li>'+esc(x)+' '+citations(x)+'</li>').join("")+'</'+tag+'>':'<p>Not recorded.</p>')+'</section>';
}
function transcriptPanel(r){
  const lines = items => (items||[]).map(s=>'<div class="segment" tabindex="-1"><time>'+esc(s.start)+'s – '+esc(s.end)+'s</time>'+(s.speaker?esc(s.speaker)+" ":"")+'<span class="'+(s.uncertain||s.issue||s.review?"unknown":"")+'">'+esc(s.text)+(s.issue?" · "+esc(s.issue):s.review||s.uncertain?" · Verify":"")+'</span></div>').join("");
  const original = '<p class="meta">'+(r.mode==="demo"?"Sample transcript":(r.recording?.language==="auto"?"Detected · ":"Selected · ")+esc(r.language||"Unknown"))+'</p><p class="transcript">'+esc(r.original_transcript||"Not available.")+'</p>'+lines(r.segments);
  const corrected=r.corrections?.length?'<h3>User corrections</h3>'+lines(r.segments.map((s,i)=>({...s,text:r.corrections[i]}))):'';
  const showTranslation=r.language!=="en" && r.english_transcript && (r.transcript_quality || !r.language.startsWith("te"));
  return '<section class="panel" id="transcript-panel"><h2>Transcript</h2><label>View<select id="transcript-view"><option>Original language</option><option>English translation</option></select></label><div id="source-text"><p class="meta">'+esc(r.transcript_quality||"Needs review")+'</p>'+original+corrected+'</div><div id="translation-text" hidden><p class="notice warning">Machine-generated. Verify measurements, ingredients and instructions.</p>'+
    (showTranslation?lines(r.english_segments)||esc(r.english_transcript):'<p>'+(r.language==="en"?"Already in English.":"Translation unavailable or withheld. Review the original.")+'</p>')+'</div></section>';
}
function sourceLink(item,segments){
  const index=segments.findIndex(s=>item.source==="Transcript "+s.start+"s");
  return index<0?esc(item.source):'<button class="text-btn evidence" data-source="'+index+'">'+esc(item.source)+'</button>';
}
function ingredientTable(items,segments){
  if(!items.length)return '<p>No clear ingredients. Add them during review.</p>';
  return '<table class="review-table"><thead><tr><th>Ingredient</th><th>Quantity</th></tr></thead><tbody>'+items.map(i=>'<tr><td>'+esc(i.name)+'<small>'+sourceLink(i,segments)+' · '+esc(i.confidence)+' confidence'+'</small></td><td class="'+(!i.quantity||i.confidence==="low"?"unknown":"")+'">'+esc(i.quantity?[i.quantity,i.unit].filter(Boolean).join(" "):"Quantity not specified")+(i.quantity_status?'<small>'+esc(i.quantity_status)+' quantity</small>':'')+'</td></tr>').join("")+'</tbody></table>';
}
function cookingGuide(r){
  const moments=r.recording?.guide||[];
  if(!moments.length)return "";
  const cards=moments.map(m=>{
    const photos=m.photos.map(photo=>{
      const url="/api/recipes/"+encodeURIComponent(r.id)+"/frames/"+Number(photo.index);
      const cue=photo.cues.length?" · Possible "+esc(photo.cues.join(", ")):"";
      return '<figure><a href="'+url+'" target="_blank" rel="noopener"><img loading="lazy" src="'+url+'" alt="Recording at '+esc(photo.seconds)+' seconds"></a><figcaption>'+esc(photo.label)+' · '+esc(photo.seconds)+'s'+cue+'</figcaption></figure>';
    }).join("");
    return '<article><button class="text-btn evidence" data-source="'+Number(m.source)+'">'+esc(m.start)+'s – '+esc(m.end)+'s · View transcript</button>'+
      '<blockquote>'+esc(m.quote)+'</blockquote><div class="cue-photos">'+photos+'</div>'+
      (m.captions||[]).map(c=>'<p class="meta">On-screen caption · '+esc(c.start)+'s · '+esc(c.text)+'</p>').join("")+m.hints.map(h=>'<p>'+esc(h)+'</p>').join("")+'</article>';
  });
  return '<section class="panel cooking-guide"><h2>Cooking checkpoints</h2><p class="meta">Review the cook’s words'+(r.corrections?.length?" with your corrections":"")+'. Nearby pictures and suggested cues need verification.</p>'+
    cards.slice(0,3).join("")+(cards.length>3?'<details><summary>Show '+(cards.length-3)+' more checkpoints</summary>'+cards.slice(3).join("")+'</details>':"")+'</section>';
}
function renderRecipe(r,edit=false){
  if(edit){renderEdit(r);return;}
  const id=esc(r.id), rec=r.recording;
  app.innerHTML='<section class="wrap page"><a class="back" href="#cookbook">← Back to cookbook</a><span class="eyebrow">'+(r.saved?"SAVED FAMILY RECIPE":"REVIEW YOUR RECIPE")+'</span><h1>'+esc(r.recipe_name)+'</h1><p class="lead">'+esc(r.description)+'</p>'+
    (r.mode==="demo"?'<div class="notice warning"><strong>Demonstration recipe.</strong> This sample is not extracted from your recording.</div>':'<div class="notice warning"><strong>'+esc(r.quality||"Needs review")+'</strong> · Check the draft against the original recording.</div>')+
    '<div class="actions"><button id="save-recipe" class="button primary" '+(r.saved?'disabled':'')+'>'+(r.saved?"Saved to cookbook ✓":"Save recipe")+'</button><a class="button secondary" href="#recipe/'+id+'/edit">Edit recipe</a><a id="download" class="button secondary" href="/api/recipes/'+id+'/pdf">Download PDF ↓</a><button type="button" class="text-btn" id="read-transcript">View transcript ↓</button></div>'+
    '<div class="facts">'+[["Preparation",r.preparation_time],["Cooking",r.cooking_time],["Servings",r.servings],["Category",r.category],["Cuisine",r.cuisine]].map(([label,value])=>'<div><small>'+label+'</small><strong>'+esc(value||"Unknown")+'</strong></div>').join("")+'</div>'+
    '<div class="recipe-layout"><div><section class="panel"><h2>Ingredients</h2>'+ingredientTable(r.ingredients,r.segments)+'</section>'+listBlock("Needs review",[...r.uncertainties,...(r.validation_notes||[])])+
    '<section class="panel"><h2>Original recording</h2>'+(rec?'<p><strong>'+esc(rec.filename)+'</strong></p><p>'+esc(rec.kind)+' · '+size(rec.size)+' · '+esc(rec.language)+'</p><p>'+esc(rec.dish)+'</p><p>'+esc(rec.description)+'</p><p>'+rec.frames.length+' sampled video frames</p>':'<p>Unavailable.</p>')+'</section></div>'+
    '<div>'+cookingGuide(r)+listBlock("Video captions (OCR · verify)",(r.captions||[]).map(c=>c.start+"s · "+c.text))+listBlock("Preparation",r.preparation_steps||[],true,r)+listBlock("Cooking instructions",r.instructions,true,r)+listBlock("Heat",r.heat||[])+listBlock("Pressure cooking",r.pressure_cooking||[])+listBlock("Frying",r.frying||[])+listBlock("Serving suggestions",r.serving_suggestions||[])+listBlock("Tips",r.tips)+listBlock("Observations",r.observations)+listBlock("Family variations",r.variations)+transcriptPanel(r)+'</div></div></section>';
  $("#read-transcript").onclick=()=>{
    $("#transcript-panel").scrollIntoView();
    $("#transcript-view").focus({preventScroll:true});
  };
  $("#transcript-view").onchange=e=>{
    $("#source-text").hidden=e.target.selectedIndex===1;
    $("#translation-text").hidden=e.target.selectedIndex===0;
  };
  document.querySelectorAll("[data-source]").forEach(button=>button.onclick=()=>{
    const view=$("#transcript-view");
    view.selectedIndex=0;
    view.onchange({target:view});
    const segment=document.querySelectorAll("#source-text .segment")[Number(button.dataset.source)];
    segment.focus({preventScroll:true});
    segment.scrollIntoView({block:"center"});
  });
  $("#download").onclick=async event=>{
    event.preventDefault();
    const link=event.currentTarget;
    if(link.dataset.busy)return;
    link.dataset.busy="true";link.textContent="Preparing PDF…";
    try {
      const response=await fetch(link.href);
      if(!response.ok||!response.headers.get("Content-Type")?.includes("application/pdf"))throw new Error("Could not create the PDF. Try again.");
      const download=document.createElement("a");
      download.href=URL.createObjectURL(await response.blob());
      download.download="andaaz-recipe.pdf";
      download.click();
      setTimeout(()=>URL.revokeObjectURL(download.href),60000);
    } catch(e){toast(e.message);}
    finally{delete link.dataset.busy;link.textContent="Download PDF ↓";}
  };
  $("#save-recipe").onclick=async()=>{const b=$("#save-recipe");b.disabled=true;try{const saved=await api("/api/recipes/"+r.id+"/save",{method:"POST"});if(b.isConnected)renderRecipe(saved);toast("Saved to your cookbook.");}catch(e){b.disabled=false;toast(e.message);}};
}
function renderEdit(r){
  const fields=[["recipe_name","Recipe name"],["description","Description"],["category","Category"],["cuisine","Regional cuisine"],["preparation_time","Preparation time"],["cooking_time","Cooking time"],["servings","Servings"]];
  const arrays=[["preparation_steps","Preparation"],["instructions","Cooking instructions"],["heat","Heat"],["pressure_cooking","Pressure cooking"],["frying","Frying"],["serving_suggestions","Serving suggestions"],["tips","Tips"],["observations","Observations"],["variations","Family variations"],["uncertainties","Uncertainties"]];
  app.innerHTML='<section class="wrap page"><a class="back" href="#recipe/'+esc(r.id)+'">← Back to recipe</a><h1>Edit your recipe.</h1><p class="lead">Leave unknown measurements blank instead of guessing.</p><form id="edit-form" class="details-form"><section class="panel"><h2>Recipe details</h2>'+fields.map(([k,label])=>'<label>'+label+'<input id="e-'+k+'" value="'+esc(r[k])+'" '+(k==="recipe_name"?"required maxlength=200":"")+'></label>').join("")+'</section><section class="panel"><h2>Ingredients</h2><div id="ingredient-rows"></div><button class="button secondary small" type="button" id="add-ingredient">+ Add ingredient</button></section><section class="panel"><h2>Instructions and notes</h2>'+arrays.map(([k,label])=>'<label>'+label+' <small>One item per line</small><textarea id="e-'+k+'">'+esc((r[k]||[]).join("\n"))+'</textarea></label>').join("")+'</section><section class="panel"><h2>Transcript corrections</h2><p>Original text and timestamps are retained. Update recipe fields above to match corrections.</p>'+r.segments.map((s,i)=>'<label>'+esc(s.start)+'s – '+esc(s.end)+'s<textarea class="correction" required>'+esc(r.corrections?.[i]??s.text)+'</textarea></label>').join("")+'</section><p class="error" role="alert" id="edit-error"></p><div class="actions"><button class="button primary" type="submit">Save changes</button><a class="button secondary" href="#recipe/'+esc(r.id)+'">Cancel</a></div></form></section>';
  const rows=$("#ingredient-rows");
  const correction=$(".correction");
  if(correction){
    const jump=document.createElement("button");
    jump.type="button";jump.className="text-btn";jump.textContent="Go to transcript corrections ↓";
    jump.onclick=()=>correction.focus();
    $("#edit-form").before(jump);
  }
  function add(i={}){
    const row=document.createElement("div");row.className="edit-row";row.dataset.original=JSON.stringify(i);
    row.innerHTML='<label>Name<input required class="iname" value="'+esc(i.name)+'"></label><label>Quantity<input class="iquantity" value="'+esc(i.quantity)+'" placeholder="Unknown"></label><label>Unit<input class="iunit" value="'+esc(i.unit)+'"></label><label>Confidence<select class="iconf">'+["low","medium","high"].map(v=>'<option '+(v===(i.confidence||"low")?"selected":"")+'>'+v+'</option>').join("")+'</select></label><button type="button" class="text-btn" aria-label="Remove ingredient">Remove</button>';
    $("button",row).onclick=()=>row.remove();rows.append(row);
  }
  r.ingredients.forEach(add);$("#add-ingredient").onclick=()=>add();
  $("#edit-form").onsubmit=async e=>{
    e.preventDefault();const data={};
    fields.forEach(([k])=>data[k]=$("#e-"+k).value.trim()||(k==="recipe_name"||k==="description"||k==="category"||k==="cuisine"?"":null));
    arrays.forEach(([k])=>data[k]=$("#e-"+k).value.split("\n").map(x=>x.trim()).filter(Boolean));
    const corrected=[...document.querySelectorAll(".correction")].map(x=>x.value.trim());
    data.corrections=corrected.some((v,i)=>v!==r.segments[i].text)?corrected:[];
    data.ingredients=[...rows.children].map(row=>{const original=JSON.parse(row.dataset.original);const item={name:$(".iname",row).value.trim(),quantity:$(".iquantity",row).value.trim()||null,unit:$(".iunit",row).value.trim()||null,confidence:$(".iconf",row).value};item.source=["name","quantity","unit","confidence"].every(k=>item[k]===original[k])?original.source:"user";return item;});
    for(const k of ["mode","original_transcript","segments","language","english_transcript","english_segments"])data[k]=r[k];
    const button=$("button[type=submit]",e.currentTarget);
    const error=$("#edit-error");
    if(!data.recipe_name||data.ingredients.some(i=>!i.name)||corrected.some(x=>!x)){
      error.textContent="Enter a name for the recipe and each ingredient. Keep text in every transcript segment.";return;
    }
    button.disabled=true;button.textContent="Saving…";
    try{await api("/api/recipes/"+r.id,json("PUT",data));if(button.isConnected)location.hash="recipe/"+r.id;toast("Recipe changes saved.");}
    catch(e){error.textContent=e.message;button.disabled=false;button.textContent="Save changes";}
  };
}
window.addEventListener("hashchange",route);route();
