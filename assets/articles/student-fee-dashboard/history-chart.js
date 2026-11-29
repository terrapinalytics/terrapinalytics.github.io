'use strict';
(() => {
  const get = id => document.getElementById(id);
  const chart = get('fee-chart');
  const controls = get('school-series');
  const summary = get('chart-selection');
  const menuLabel = get('school-menu-label');
  const from = get('chart-from');
  const through = get('chart-through');
  const metric = get('chart-values');
  const data = new Map();
  const years = new Set();
  for (const row of document.querySelectorAll('#history tbody tr')) {
    const school = row.dataset.school;
    const year = Number(row.cells[1].textContent.trim().slice(0,4));
    years.add(year);
    if (!data.has(school)) data.set(school,new Map());
    // Annual charges are in whole dollars. Fiscal-year revenue is a separate measure.
    if (row.dataset.rate === 'true') data.get(school).set(year,Number(row.cells[2].textContent.replace(/[^\d.]/g,'')));
    for (const i of [2,4,5]) row.cells[i].dataset.sortValue = row.cells[i].firstChild?.textContent.trim() ?? '';
  }
  const allYears = [...years].sort((a,b)=>a-b);
  const yearLabel = year => `${year}–${String((year+1)%100).padStart(2,'0')}`;
  for (const year of allYears) {
    from.add(new Option(yearLabel(year),year));
    through.add(new Option(yearLabel(year),year));
  }
  from.value = 2019;
  through.value = 2026;
  from.addEventListener('change',()=>{
    if (+from.value>+through.value) through.value=from.value;
    render();
  });
  through.addEventListener('change',()=>{
    if (+through.value<+from.value) from.value=through.value;
    render();
  });
  metric.addEventListener('change',render);

  const defaultSchools = new Set(['Virginia Tech','Georgia Tech','Georgia','Oklahoma State','Florida','Maryland',
    'West Virginia','Louisville','Clemson','South Carolina','Minnesota']);
  const schoolColors = {
    'Arizona State':'#8c1d40', Auburn:'#0c2340', Clemson:'#f56600', Colorado:'#a68c4f',
    Florida:'#0021a5', 'Florida State':'#782f40', Georgia:'#ba0c2f', 'Georgia Tech':'#9f884b',
    Louisville:'#ad0000', Maryland:'#e03a3e', Miami:'#005030', Minnesota:'#7a0019',
    'NC State':'#cc0000', 'North Carolina':'#427faf', Northwestern:'#4e2a84',
    'Oklahoma State':'#ff7300', 'South Carolina':'#73000a', 'Texas Tech':'#c00b29',
    UCF:'#987a42', Utah:'#b50820', Virginia:'#232d4b', 'Virginia Tech':'#630031',
    'West Virginia':'#002855'
  };
  const choices = [...data.keys()].sort().map(name => {
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = defaultSchools.has(name);
    const color = schoolColors[name] ?? '#47525a';
    const swatch = document.createElement('span');
    swatch.className = 'series-color';
    swatch.style.backgroundColor = color;
    swatch.setAttribute('aria-hidden','true');
    label.append(input,swatch,name);
    controls.append(label);
    input.addEventListener('change',render);
    return {name,input,color};
  });
  const chartPanel=chart.parentElement;
  const tooltip=get('fee-tooltip');
  const compactChart=matchMedia("(max-width:700px)");
  const dollars = new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});
  const feeDollars = new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',minimumFractionDigits:0,maximumFractionDigits:2});
  const indices = new Intl.NumberFormat('en-US',{maximumFractionDigits:0});
  const newCharges = new Set(['West Virginia','Louisville','Clemson','South Carolina','Minnesota']);
  const firstFeeYear = 2025;

  function amount(name,year,mode) {
    const fee = data.get(name).get(year);
    if (mode !== 'standalone' || !newCharges.has(name)) return fee;
    if (year < firstFeeYear) return 0;
    // The article tracks the new Minnesota facilities fee apart from the stadium fee.
    return name === 'Minnesota' ? 200 : fee;
  }

  function svg(tag, attributes, content) {
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [key,value] of Object.entries(attributes)) node.setAttribute(key,value);
    if (content !== undefined) node.textContent = content;
    return node;
  }

  let inspection;
  let activeYear;

  function hideTooltip() {
    activeYear=undefined;
    tooltip.hidden=true;
    inspection?.guide.setAttribute('visibility','hidden');
  }

  function showYear(year) {
    const {guide,points,x,top,mode}=inspection;
    if (year===activeYear) return;
    const entries=points.get(year);
    if (!entries?.length) { hideTooltip(); return; }
    activeYear=year;
    const heading=document.createElement('strong');
    heading.textContent=yearLabel(year)+' annual fees';
    const list=document.createElement('ul');
    for (const {choice,value} of entries) {
      const row=document.createElement('li');
      const swatch=document.createElement('span');
      swatch.className='series-color';
      swatch.style.backgroundColor=choice.color;
      swatch.setAttribute('aria-hidden','true');
      const fee=data.get(choice.name).get(year);
      const extra=mode==='annual' ? '' : mode==='index' ? ` (index ${indices.format(value)})` :
        ` (${value>0?'+':''}${feeDollars.format(value)} change)`;
      row.append(swatch,`${choice.name} · ${fee===undefined?'annual fee unavailable':feeDollars.format(fee)}${extra}`);
      list.append(row);
    }
    tooltip.replaceChildren(heading,list);
    tooltip.hidden=false;
    guide.setAttribute('x1',x(year));
    guide.setAttribute('x2',x(year));
    guide.setAttribute('visibility','visible');

    const rect=chart.getBoundingClientRect();
    const scale=rect.width/chart.viewBox.baseVal.width;
    const pointX=rect.left+x(year)*scale;
    const right=pointX+12;
    const left=pointX-tooltip.offsetWidth-12;
    const maxX=document.documentElement.clientWidth-tooltip.offsetWidth-8;
    tooltip.style.left=`${Math.max(8,Math.min(maxX,right<=maxX?right:left))}px`;
    tooltip.style.top=`${Math.max(8,rect.top+top*scale)}px`;
  }

  function inspectPointer(event) {
    const {left,right,top,bottom,first,last,points}=inspection;
    const rect=chart.getBoundingClientRect();
    const scale=chart.viewBox.baseVal.width/rect.width;
    const px=(event.clientX-rect.left)*scale, py=(event.clientY-rect.top)*scale;
    if (px<left-7 || px>right+7 || py<top-8 || py>bottom+8) { hideTooltip(); return; }
    const year=Math.max(first,Math.min(last,Math.round(first+(px-left)/(right-left)*(last-first))));
    if (points.has(year)) showYear(year);
    else hideTooltip();
  }

  chart.addEventListener('pointermove',event=>{if(event.pointerType!=='touch') inspectPointer(event);});
  chart.addEventListener('pointerdown',event=>{if(event.pointerType==='touch') inspectPointer(event);});
  chart.addEventListener('pointerleave',event=>{if(event.pointerType!=='touch') hideTooltip();});
  chartPanel.addEventListener('blur',hideTooltip);
  chartPanel.addEventListener('scroll',hideTooltip);
  document.addEventListener('pointerdown',event=>{if(!chartPanel.contains(event.target)) hideTooltip();});
  chartPanel.addEventListener('keydown',event=>{
    if (event.key==='Escape') { hideTooltip(); return; }
    if (event.key!=='ArrowLeft' && event.key!=='ArrowRight') return;
    const years=[...inspection.points.keys()];
    if (!years.length) return;
    event.preventDefault();
    const index=years.indexOf(activeYear);
    const next=index<0 ? (event.key==='ArrowLeft'?years.length-1:0) :
      Math.max(0,Math.min(years.length-1,index+(event.key==='ArrowLeft'?-1:1)));
    showYear(years[next]);
  });

  function render() {
    hideTooltip();
    const compact=compactChart.matches;
    const width=compact?Math.max(240,chartPanel.clientWidth):920;
    const left=compact?52:76,right=width-(compact?14:23),top=28,bottom=compact?225:289;
    chart.setAttribute("viewBox",`0 0 ${width} ${compact?265:340}`);
    const first=+from.value,last=+through.value,mode=metric.value;
    const format = mode==='index' ? indices : dollars;
    const x = year => first===last ? (left+right)/2 : left+(right-left)*(year-first)/(last-first);
    const selected=choices.filter(choice=>choice.input.checked);
    menuLabel.textContent=`Schools (${selected.length} selected)`;

    const excluded=[];
    const lines=selected.flatMap(choice=>{
      const base=amount(choice.name,first,mode);
      if (mode!=='annual' && (base===undefined || (mode==='index'&&base===0))) {
        excluded.push(choice.name); return [];
      }
      const points=[];
      for (let year=first;year<=last;year++) {
        const value=amount(choice.name,year,mode);
        if (value===undefined) continue;
        points.push([year,mode==='annual'?value:mode==='index'?100*value/base:value-base]);
      }
      if (!points.length) { excluded.push(choice.name); return []; }
      return [{...choice,points}];
    });
    const notes=[lines.length?'Showing '+lines.map(choice=>choice.name).join(', ')+'.':'No series to display.'];
    if (excluded.length) notes.push('No usable data for this view: '+excluded.join(', ')+'.');
    if(mode==='standalone') notes.push('New standalone charges start at $0 before launch. Minnesota’s separate stadium fee is excluded from its line.');
    summary.textContent=notes.join(' ');
    const title=metric.selectedOptions[0].textContent;
    chart.replaceChildren(svg('title',{id:'chart-title'},title),
      svg('desc',{id:'chart-summary'},summary.textContent+' Annual observations are available below.'));
    const values=lines.flatMap(line=>line.points.map(([,value])=>value));
    const lo=Math.min(0,...values),hi=Math.max(25,...values);
    const raw=(hi-lo)/5, power=10**Math.floor(Math.log10(raw));
    const step=power*[1,2,2.5,5,10].find(factor=>factor>=raw/power);
    const lower=Math.floor(lo/step)*step,upper=Math.ceil(hi/step)*step;
    const y=value=>bottom-(bottom-top)*(value-lower)/(upper-lower);
    if(first<firstFeeYear && last>=firstFeeYear){
      const shadeX=(x(firstFeeYear-1)+x(firstFeeYear))/2;
      chart.append(svg('rect',{x:shadeX,y:top,width:right-shadeX,height:bottom-top,fill:'#f6ede4'}),
        svg('text',{x:shadeX-5,y:top-8,'text-anchor':'end',fill:'#704f37','font-size':12},compact?'Revenue sharing':'Athlete revenue sharing begins'));
    }
    for(let v=lower;v<=upper;v+=step){
      chart.append(svg('line',{x1:left,x2:right,y1:y(v),y2:y(v),stroke:v===0?'#aab5b9':'#d9dedf'}),
        svg('text',{x:left-9,y:y(v)+4,'text-anchor':'end',fill:'#47525a','font-size':13},format.format(v)));
    }
    const tickInterval=Math.max(1,Math.ceil((last-first)/(compact?4:7)));
    for(let year=first;year<=last;year++){
      if(year!==last && (year-first)%tickInterval) continue;
      if(year!==first && year!==last && last-year<tickInterval/2) continue;
      chart.append(svg('text',{x:x(year),y:compact?249:320,'text-anchor':year===last&&year!==first?'end':'middle',fill:'#47525a','font-size':13},yearLabel(year)));
    }
    const guide=svg('line',{y1:top,y2:bottom,stroke:'#87959c','stroke-dasharray':'3 3',visibility:'hidden','pointer-events':'none'});
    chart.append(guide);
    const points=new Map();
    for(let year=first;year<=last;year++){
      const entries=lines.flatMap(choice=>choice.points.filter(([pointYear])=>pointYear===year).map(([,value])=>({choice,value})));
      if(entries.length) points.set(year,entries);
    }
    inspection={guide,points,x,first,last,left,right,top,bottom,mode};
    for(const choice of lines){
      const color=choice.color;
      let path='',previous=null;
      for(const [year,value] of choice.points){
        path+=(previous===year-1?' L':' M')+x(year)+' '+y(value);
        previous=year;
      }
      const attrs={d:path,fill:'none',stroke:color,'stroke-width':2.4,'stroke-linejoin':'round'};
      if(mode==='standalone'&&newCharges.has(choice.name)) attrs['stroke-dasharray']='6 4';
      chart.append(svg('path',attrs));
      for(const [year,value] of choice.points){
        const point=svg('circle',{cx:x(year),cy:y(value),r:3.7,fill:color,stroke:'#fff','stroke-width':.75});
        chart.append(point);
      }
    }
  }
  render();
  let previousWidth=chartPanel.clientWidth;
  new ResizeObserver(()=>{
    const width=chartPanel.clientWidth;
    if (width!==previousWidth) { previousWidth=width; render(); }
  }).observe(chartPanel);
  compactChart.addEventListener("change",render);
})();
