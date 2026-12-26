"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const family = JSON.parse($("family").textContent);
  const people = {};
  const ids = Object.keys(family.people);
  const links = family.relationships;
  const stage = $("stage");
  const world = $("world");
  const cards = $("cards");
  const edges = $("edges");
  const svgNS = "http://www.w3.org/2000/svg";
  const W = 194, minCardHeight = 136, gap = 58;
  let H = minCardHeight;
  const parents = {}, children = {}, partners = {}, neighbors = {};
  const unions = new Map();
  const pairKey = (a,b) => [a,b].sort().join(":");
  // Keep the embedded records year-first. Reverse only the known parts for display and search.
  const displayDate = value => value.split("-").reverse().join("-");
  for (const id of ids) {
    const person = family.people[id];
    people[id] = {...person, birth_date: displayDate(person.birth_date), death_date: displayDate(person.death_date)};
    parents[id] = [];
    children[id] = [];
    partners[id] = [];
    neighbors[id] = [];
  }
  for (const r of links) {
    const a = r.from, b = r.to;
    neighbors[a].push(b);
    neighbors[b].push(a);
    if (r.kind === "parent") {
      children[a].push(b);
      parents[b].push(a);
    } else {
      partners[a].push(b);
      partners[b].push(a);
      unions.set(pairKey(a,b), r);
    }
  }

  let selected = null, focus = null;
  let folded = new Set(), positions = new Map();
  let width = 0, height = 0, scale = 1, x = 0, y = 0, minScale = .06;
  const name = id => [people[id].first_name, people[id].last_name].filter(Boolean).join(" ") || "Unnamed person";
  const years = id => {
    const p = people[id], a = p.birth_date, b = p.death_date;
    if (b) return (a || "?") + " – " + b;
    return a ? "b. " + a : "Dates unknown";
  };
  const average = nums => nums.reduce((sum,n) => sum+n, 0) / nums.length;
  const uniq = array => Array.from(new Set(array));
  const capitalize = s => s[0].toUpperCase()+s.slice(1);
  function node(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function button(label, cls, handler) {
    const el = node("button", cls, label);
    el.addEventListener("click", handler);
    return el;
  }
  function icon(id) {
    const svg = document.createElementNS(svgNS,"svg");
    const use = document.createElementNS(svgNS,"use");
    use.setAttribute("href","#"+id);
    svg.setAttribute("aria-hidden","true");
    svg.append(use);
    return svg;
  }
  function svgShape(tag, cls, attrs) {
    const el = document.createElementNS(svgNS,tag);
    el.setAttribute("class",cls);
    for (const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
    edges.append(el);
  }
  function path(d, cls="ancestry") {
    svgShape("path",cls,{d});
  }

  // Connected components and family filters use the same iterative walk.
  function walk(starts, next, allowed=null) {
    const reached = new Set();
    const queue = [...starts];
    for (const key of queue) {
      if (reached.has(key) || (allowed && !allowed.has(key))) continue;
      reached.add(key);
      for (const relative of next[key]) queue.push(relative);
    }
    return reached;
  }
  function visibleIds() {
    const visible = new Set(ids);
    if (focus) {
      const descendants = walk([focus],children);
      const relatives = new Set([focus,...partners[focus],...walk([focus],parents),
        ...descendants,...parents[focus].flatMap(p=>children[p])]);
      // Include co-parents, even when the record has no marriage or partnership.
      for (const child of descendants) {
        for (const parent of parents[child]) relatives.add(parent);
      }
      for (const id of visible) if (!relatives.has(id)) visible.delete(id);
    }
    // Store collapsed branch roots so either co-parent can expand shared children.
    const hidden = walk(folded, children);
    for (const id of hidden) visible.delete(id);
    for (const id of visible) {
      // Remove isolated partners of a hidden descendant. A lone parent must
      // stay on the page even when all of their children have been folded.
      if (partners[id].length && neighbors[id].every(other=>hidden.has(other))) visible.delete(id);
    }
    return visible;
  }

  // Start with groups of partners. A parent DAG may cease to be acyclic when
  // partners are grouped. In that case rank the people individually instead.
  function generations(component, groupPartners=true) {
    const unplaced = new Set(component), groups = [], owner = new Map();
    for (const id of component) {
      if (!unplaced.has(id)) continue;
      const members = groupPartners ? [...walk([id], partners, component)] : [id];
      const block = {members, before:new Set(), after:new Set(), row:0};
      groups.push(block);
      for (const member of members) {
        owner.set(member,block);
        unplaced.delete(member);
      }
    }
    for (const id of component) {
      for (const child of children[id]) {
        if (!component.has(child)) continue;
        const a = owner.get(id), b = owner.get(child);
        a.after.add(b);
        b.before.add(a);
      }
    }
    const ready = groups.filter(b=>!b.before.size);
    for (const b of groups) b.indegree = b.before.size;
    for (const block of ready) {
      for (const child of block.after) {
        child.row = Math.max(child.row, block.row + 1);
        if (!--child.indegree) ready.push(child);
      }
    }
    if (ready.length !== groups.length) return generations(component,false);
    const rows = [];
    for (const block of ready.reverse()) {
      if (block.after.size) block.row = Math.min(...[...block.after].map(b=>b.row))-1;
      (rows[block.row] ||= []).push(block);
    }
    return rows;
  }

  // Extend a line of partners at either end. Adjacent pairs can share a
  // junction for their children. Prefer a current union when space is tight.
  function orderPartners(members) {
    const hub = members.reduce((a,b)=>partners[b].length>partners[a].length ? b : a);
    const remaining = new Set(members);
    remaining.delete(hub);
    const ordered = [hub];
    while (remaining.size) {
      let choice, score = -1, atStart = false;
      for (const end of [ordered[0], ordered.at(-1)]) {
        for (const candidate of partners[end]) {
          if (!remaining.has(candidate)) continue;
          const current = unions.get(pairKey(end,candidate)).detail === "current";
          const priority = (current ? 2 : 0) + Number(partners[candidate].length>1);
          if (priority>score) {
            choice = candidate;
            score = priority;
            atStart = end===ordered[0];
          }
        }
      }
      if (!choice) choice = remaining.values().next().value;
      if (atStart) ordered.unshift(choice);
      else ordered.push(choice);
      remaining.delete(choice);
    }
    return ordered;
  }

  // Keep partner groups together, then move whole blocks towards their relatives.
  // Project desired centers onto a row with a fixed minimum spacing.
  function arrange(component) {
    const rows = generations(component);
    const local = new Map();
    const weights = id => parents[id].filter(p=>local.has(p)).map(p=>local.get(p).x);
    const center = block => block.members.flatMap(weights);
    for (const [r, row] of rows.entries()) {
      for (const block of row) {
        const points = center(block);
        block.target = points.length ? average(points) : 0;
        const members = block.members;
        members.sort((a,b) => {
          const A = weights(a), B = weights(b);
          if (A.length && B.length) return average(A)-average(B);
          return 0;
        });
        if (members.length > 2) block.members = orderPartners(members);
        block.span = (members.length-1)*(W+gap);
      }
      row.reverse().sort((a,b)=>a.target-b.target);
      let left = -(row.reduce((sum,b)=>sum+b.span+W+gap+40,0)-W-gap-40)/2;
      for (const block of row) {
        block.members.forEach((id,i)=>local.set(id,{x:left+i*(W+gap), row:r}));
        left += block.span+W+gap+40;
      }
    }
    function align(row, relatives) {
      const lanes = [];
      let start = 0;
      for (const block of row) {
        const wanted = [];
        for (const [index,id] of block.members.entries()) {
          for (const key of relatives[id]) {
            if (local.has(key)) wanted.push(local.get(key).x-index*(W+gap));
          }
        }
        const target = wanted.length ? average(wanted) : local.get(block.members[0]).x;
        let lane = {sum:target-start, count:1, entries:[{block,start}]};
        while (lanes.length && lanes.at(-1).sum/lanes.at(-1).count > lane.sum/lane.count) {
          const last = lanes.pop();
          lane = {sum:lane.sum+last.sum, count:lane.count+last.count, entries:last.entries.concat(lane.entries)};
        }
        lanes.push(lane);
        start += block.span+W+gap+40;
      }
      for (const lane of lanes) {
        for (const {block,start} of lane.entries) {
          block.members.forEach((id,i)=>local.get(id).x=start+lane.sum/lane.count+i*(W+gap));
        }
      }
    }
    for (let pass=0; pass<3; pass++) {
      for (const row of [...rows].reverse()) align(row,children);
      for (const row of rows.slice(1)) align(row,parents);
    }
    return {local,rows};
  }

  function layout(visible) {
    positions.clear();
    width = height = 0;
    const unplaced = new Set(visible);
    let levels = 0;
    for (const id of visible) {
      if (!unplaced.has(id)) continue;
      const component = walk([id],neighbors,visible);
      const {local,rows} = arrange(component);
      levels = Math.max(levels,rows.length);
      const xs = [...local.values()].map(point=>point.x);
      const left = Math.min(...xs);
      const right = width + Math.max(...xs) - left + W;
      const pitch = H + 95;
      for (const [key,point] of local) {
        const pos = {x:point.x-left+width+W/2, y:point.row*pitch, row:point.row};
        pos.bypass = pos.x < (width+right)/2 ? width-22 : right+22;
        positions.set(key,pos);
        height = Math.max(height,pos.y+H);
        unplaced.delete(key);
      }
      width = right + 110;
    }
    width = Math.max(0,width-110);
    return levels;
  }

  function drawLines() {
    edges.replaceChildren();
    edges.setAttribute("width",width);
    edges.setAttribute("height",height);
    const midpoints = new Map();
    const lanes = new Map();
    function lane(key) {
      const offset = (lanes.get(key)||0)%5;
      lanes.set(key,offset+1);
      return offset*8;
    }
    for (const [key, edge] of unions) {
      let a = positions.get(edge.from), b = positions.get(edge.to);
      if (!a || !b) continue;
      const type = edge.detail === "current" ? "couple" : "couple former";
      if (a.x>b.x) [a,b]=[b,a];
      if (a.row===b.row && b.x-a.x<W+gap+1) {
        path("M"+(a.x+W/2)+" "+(a.y+H/2)+"H"+(b.x-W/2),type);
        midpoints.set(key,{x:(a.x+b.x)/2, y:a.y+H/2, row:a.row, bypass:a.bypass});
      } else {
        // Nonadjacent partners get their own line above the generation.
        const track = Math.min(a.y,b.y) - 18 - lane("partners"+Math.min(a.row,b.row));
        path("M"+a.x+" "+a.y+"V"+track+"H"+b.x+"V"+b.y,type);
      }
    }
    const families = new Map();
    for (const [id,child] of positions) {
      const adults = parents[id].filter(key=>positions.has(key)).sort();
      if (!adults.length) continue;
      const group = adults.join(":")+"@"+child.row;
      if (!families.has(group)) families.set(group,{adults,kids:[]});
      families.get(group).kids.push(child);
    }
    const used = new Set();
    for (const {adults,kids} of families.values()) {
      const joint = midpoints.get(adults.join(":"));
      if (joint) used.add(joint);
      const sources = joint ? [joint] : adults.map(id=>positions.get(id));
      const sink = kids[0].y-43+lane("parent"+kids[0].row);
      const stops = kids.map(p=>p.x);
      const branches = [];
      for (const p of sources) {
        const start = joint ? p.y : p.y+H;
        let track = p.x;
        if (p.row+1 < kids[0].row) {
          // A skipped generation runs down the outside of its component.
          const early = p.y+H+29;
          track = p.bypass;
          branches.push("M"+p.x+" "+start+"V"+early+"H"+track+"V"+sink);
        } else {
          branches.push("M"+p.x+" "+start+"V"+sink);
        }
        stops.push(track);
      }
      branches.push("M"+Math.min(...stops)+" "+sink+"H"+Math.max(...stops));
      for (const child of kids) branches.push("M"+child.x+" "+sink+"V"+child.y);
      // Separate crossings visually from actual family junctions.
      const d = branches.join(" ");
      path(d,"clearance");
      path(d);
    }
    for (const point of midpoints.values()) {
      svgShape("circle","junction",{cx:point.x, cy:point.y, r:used.has(point)?5:4});
    }
  }

  const palettes = [["#deece1","#396749"], ["#f3e5cd","#88613a"], ["#e1ebf2","#41617d"],
                    ["#f5e1db","#974f49"], ["#e9e3f0","#6d5486"], ["#d9eceb","#326c6a"]];
  function portrait(id, interactive=false) {
    const p = people[id], photo = p.profile_photo;
    const el = node(interactive && photo ? "button":"span","portrait");
    if (photo) {
      const img = node("img");
      img.alt = "Portrait of "+name(id);
      img.src = family.images[photo];
      img.draggable = false;
      el.append(img);
      if (interactive) el.onclick = ()=>openPhoto(id,photo);
    } else {
      const initials = [p.first_name,p.last_name].filter(Boolean).map(s=>Array.from(s)[0]).join("");
      const index = Array.from(name(id)).reduce((acc,c)=>acc+c.codePointAt(0),0)%palettes.length;
      el.style.setProperty("--wash",palettes[index][0]);
      el.style.setProperty("--tint",palettes[index][1]);
      el.textContent = initials.toUpperCase() || "?";
      el.setAttribute("aria-hidden","true");
    }
    return el;
  }
  function drawCard(id,visible) {
    const el = node("div","member");
    el.id = "person-"+id;
    el.style.width = W+"px";
    el.classList.toggle("selected",id===selected);
    const card = button("", "card", ()=>showPerson(id));
    card.setAttribute("aria-label",name(id)+", "+years(id));
    card.title = name(id);
    card.append(portrait(id),node("span","name",name(id)),node("span","years",years(id)));
    el.append(card);
    const branch = children[id].filter(key=>visible.has(key) || folded.has(key));
    if (branch.length) {
      const closed = branch.every(key=>!visible.has(key));
      const control = button("", "branch", ()=>{
        for (const child of branch) {
          if (closed) folded.delete(child);
          else folded.add(child);
        }
        if (selected && !visibleIds().has(selected)) closeDetails(false);
        draw();
        $("person-"+id)?.querySelector(".branch")?.focus({preventScroll:true});
      });
      control.classList.toggle("folded",closed);
      control.title = (closed?"Expand":"Collapse")+" descendants of "+name(id);
      control.setAttribute("aria-label",control.title);
      control.setAttribute("aria-expanded",String(!closed));
      control.append(icon(closed?"plus":"minus"));
      el.append(control);
    }
    cards.append(el);
  }
  function draw() {
    const visible = visibleIds();
    cards.replaceChildren();
    for (const id of visible) drawCard(id,visible);

    // Measure natural heights in unscaled pixels. Batch reads before changing styles.
    const crowded = [...cards.children].filter(el=>el.offsetHeight>minCardHeight);
    for (const el of crowded) el.classList.add("compact");
    // Leave room for unusually long names and use the same height for the SVG links.
    H = crowded.reduce((max,el)=>Math.max(max,el.offsetHeight),minCardHeight);
    const levels = layout(visible);
    for (const [id,pos] of positions) {
      const el = $("person-"+id);
      Object.assign(el.style,{left:(pos.x-W/2)+"px",top:pos.y+"px",height:H+"px"});
    }
    drawLines();
    $("empty").hidden = ids.length>0;
    $("count").textContent = visible.size+" "+(visible.size===1?"person":"people")+"  ·  "+
      levels+" "+(levels===1?"generation":"generations");
    $("filters").hidden = !focus && !folded.size;
    $("mode").textContent = focus ? "Family of "+name(focus) : "Branches collapsed";
    fit();
  }

  function transform() {
    world.style.transform = "translate("+x+"px,"+y+"px) scale("+scale+")";
    $("scale").textContent = (scale<.01?"<1":Math.round(scale*100))+"%";
  }
  function fit() {
    const mobile = window.innerWidth<=800;
    const padTop = mobile || !$("filters").hidden ? 67:30;
    const available = Math.max(80,stage.clientHeight-padTop-90);
    scale = Math.min(1.15, (stage.clientWidth-(mobile?34:88))/Math.max(width,1),available/Math.max(height,1));
    minScale = Math.min(scale,.15);
    x = (stage.clientWidth-width*scale)/2;
    y = padTop + (available-height*scale)/2;
    transform();
  }
  function zoom(multiplier,cx=stage.clientWidth/2,cy=stage.clientHeight/2) {
    const next = Math.max(minScale,Math.min(3,scale*multiplier));
    x = cx-(cx-x)*next/scale;
    y = cy-(cy-y)*next/scale;
    scale = next;
    transform();
  }
  function center(id) {
    const p = positions.get(id);
    if (!p) return;
    scale = Math.max(1,scale);
    x = stage.clientWidth/2-p.x*scale;
    y = (stage.clientHeight-45)/2-(p.y+H/2)*scale;
    transform();
  }

  function openPhoto(id,path) {
    $("enlarged").src = family.images[path];
    $("enlarged").alt = "Photograph of "+name(id);
    $("viewer").showModal();
  }
  function showPerson(id) {
    $("results").hidden = true;
    if (!positions.has(id)) {
      folded.clear();
      focus = null;
      draw();
    }
    $("person-"+selected)?.classList.remove("selected");
    selected = id;
    const person = people[id];
    $("person-"+id).classList.add("selected");
    $("detail").hidden = false;
    document.querySelector("main").classList.add("details");
    const story = $("story");
    story.replaceChildren(portrait(id,true),node("h2","",name(id)),node("p","caption",years(id)));
    const nearby = button("Focus on family", "primary", ()=>{
      focus = id;
      folded.clear();
      closeDetails(false);
      draw();
      stage.focus({preventScroll:true});
    });
    nearby.prepend(icon("focus"));
    story.append(nearby);
    for (const [label,keys] of [
      ["Middle name", ["middle_name"]],
      ["Maiden name", ["maiden_name"]],
      ["Born", ["birth_date","birth_place"]],
      ["Died", ["death_date","death_place"]]
    ]) {
      const value = keys.map(k=>person[k]).filter(Boolean).join(" · ");
      if (value) {
        const p = node("p","",value);
        p.prepend(node("strong","",label));
        story.append(p);
      }
    }
    const relatives = [];
    for (const edge of links) {
      if (edge.from!==id && edge.to!==id) continue;
      const isFrom = edge.from===id;
      const other = isFrom ? edge.to : edge.from;
      let role = edge.kind==="marriage"?"Spouse":"Partner";
      if (edge.kind==="parent") role = isFrom?"Child":"Parent";
      relatives.push([other,role+" · "+capitalize(edge.detail)]);
    }
    const secondDegree = [
      ["Sibling", parents[id].flatMap(p=>children[p])],
      ["Grandparent",parents[id].flatMap(p=>parents[p])],
      ["Grandchild",children[id].flatMap(c=>children[c])]
    ];
    for (const [role,keys] of secondDegree) {
      for (const key of uniq(keys)) {
        if (key!==id && !neighbors[id].includes(key)) relatives.push([key,role]);
      }
    }
    if (relatives.length) story.append(node("h3","","Family"));
    for (const [key,label] of relatives) {
      const row = button("", "relative", ()=>showPerson(key));
      row.append(node("span","",name(key)),node("small","",label));
      story.append(row);
    }
    for (const [field,title] of [["biography","Biography"],["notes","Personal notes"]]) {
      if (person[field]) story.append(node("h3","",title), node("p","",person[field]));
    }
    const photos = [person.profile_photo,...person.photos].filter(Boolean);
    if (photos.length) {
      const album = node("div","album");
      for (const path of photos) {
        const photo = button("", "photo", ()=>openPhoto(id,path));
        const img = node("img");
        img.alt = "Enlarge photo of "+name(id);
        img.src = family.images[path];
        photo.append(img);
        album.append(photo);
      }
      story.append(node("h3","","Photographs"),album);
    }
    $("detail").scrollTop = 0;
    $("dismiss").focus({preventScroll:true});
    center(id);
  }

  function closeDetails(refit=true) {
    $("detail").hidden = true;
    document.querySelector("main").classList.remove("details");
    if (refit) {
      fit();
      $("person-"+selected)?.querySelector(".card").focus({preventScroll:true});
    }
  }
  function reset() {
    focus = selected = null;
    folded.clear();
    closeDetails(false);
    $("query").value = "";
    $("results").hidden = true;
    draw();
  }
  function normalize(s) {
    return s.normalize("NFD").replace(/\p{M}/gu,"").toLowerCase();
  }
  function search() {
    const q = normalize($("query").value.trim());
    $("results").replaceChildren();
    $("results").hidden = !q;
    if (!q) return;
    const matches = ids.filter(id=>normalize([name(id), people[id].middle_name, people[id].maiden_name,
      people[id].birth_date, people[id].death_date,
      family.people[id].birth_date, family.people[id].death_date].join(" ")).includes(q));
    if (!matches.length) $("results").append(node("p","","No matching people"));
    for (const id of matches) {
      const item = button("", "", ()=>{
        $("query").value = "";
        showPerson(id);
      });
      item.append(node("span","",name(id)),node("small","",years(id)));
      $("results").append(item);
    }
  }
  $("query").addEventListener("input", search);
  $("query").addEventListener("focus", search);
  document.querySelector(".search").addEventListener("keydown",event=>{
    const current = document.activeElement;
    if (event.key==="Enter" && current===$("query")) {
      event.preventDefault();
      $("results").querySelector("button")?.click();
    } else if (event.key==="ArrowDown" || event.key==="ArrowUp") {
      event.preventDefault();
      const direction = event.key==="ArrowDown"?"nextElementSibling":"previousElementSibling";
      if (current===$("query")) $("results").querySelector("button")?.focus();
      else (current[direction] || $("query")).focus();
    }
  });
  document.addEventListener("pointerdown",e=>{
    if (!e.target.closest(".search")) $("results").hidden=true;
  });
  $("dismiss").onclick = ()=>closeDetails();
  $("closePhoto").onclick = ()=>$("viewer").close();
  $("viewer").onclick = e=>{ if (e.target===$("viewer")) $("viewer").close(); };
  $("in").onclick = ()=>zoom(1.25);
  $("out").onclick = ()=>zoom(.8);
  $("scale").onclick = ()=>zoom(1/scale);
  $("reset").onclick = $("everyone").onclick = reset;
  stage.addEventListener("wheel",e=>{
    e.preventDefault();
    const box=stage.getBoundingClientRect();
    zoom(Math.exp(-Math.max(-200,Math.min(e.deltaY,200))*.0025),e.clientX-box.left,e.clientY-box.top);
  },{passive:false});

  const pointers = new Map();
  let dragging = false;
  function distance() {
    const [a,b] = pointers.values();
    return Math.hypot(a.x-b.x,a.y-b.y) || 1;
  }
  stage.addEventListener("pointerdown",e=>{
    if (e.button!==0) return;
    if (!pointers.size) dragging=false;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
  });
  stage.addEventListener("pointermove",e=>{
    const prev = pointers.get(e.pointerId);
    if (!prev) return;
    const dx=e.clientX-prev.x, dy=e.clientY-prev.y;
    if (!dragging && Math.hypot(dx,dy)<4) return;
    dragging=true;
    stage.classList.add("dragging");
    stage.setPointerCapture(e.pointerId);
    const before = pointers.size===2 ? distance() : 0;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if (before) {
      const [a,b]=pointers.values();
      const box = stage.getBoundingClientRect();
      zoom(distance()/before,(a.x+b.x)/2-box.left,(a.y+b.y)/2-box.top);
    } else {
      x+=dx; y+=dy; transform();
    }
  });
  for (const event of ["pointerup","pointercancel","lostpointercapture"]) {
    window.addEventListener(event,e=>{
      pointers.delete(e.pointerId);
      if (!pointers.size) stage.classList.remove("dragging");
    });
  }
  stage.addEventListener("click", e=>{
    if (dragging && e.detail>0) {
      e.stopPropagation();
      e.preventDefault();
      dragging=false;
    }
  },true);
  document.addEventListener("keydown",e=>{
    if ($("viewer").open || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key==="Escape") {
      if (!$("results").hidden) $("results").hidden=true;
      else if (!$("detail").hidden) closeDetails();
      return;
    }
    if (e.target.tagName==="INPUT") return;
    if (e.key==="+" || e.key==="=") zoom(1.25);
    if (e.key==="-") zoom(.8);
    if (e.key==="0") reset();
    if (e.key==="/") { e.preventDefault(); $("query").focus(); }
    const arrow = {ArrowLeft:[70,0],ArrowRight:[-70,0],ArrowUp:[0,70],ArrowDown:[0,-70]}[e.key];
    if (arrow && !e.target.closest("aside, .search")) {
      e.preventDefault();
      x+=arrow[0]; y+=arrow[1]; transform();
    }
  });
  window.addEventListener("resize",()=>{ fit(); if (!$("detail").hidden) center(selected); });
  draw();
})();

