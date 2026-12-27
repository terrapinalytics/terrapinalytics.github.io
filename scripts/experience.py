"""Add page-specific previews and tools after Quarto renders the site."""
from pathlib import Path
from html import escape, unescape
import base64, json, re, shutil, subprocess, tempfile

HOST = 'https://terrapinalytics.github.io'
GROUPS = ['football-success football-officiating recruiting program-rankings coaching',
          'maryland-basketball-live cbb-program-rankings officiating cbb-recruiting cbb-carousel',
          'championships student-athletics-costs finance athletics-spending-index']
RELATED = {'cbb-carousel':['cbb-program-rankings','coaching'],
           'cbb-recruiting':['recruiting','cbb-program-rankings'],
           'cbb-program-rankings':['finance','program-rankings'], 'finance':['athletics-spending-index','student-athletics-costs'],
           'program-rankings':['recruiting','cbb-program-rankings'], 'championships':['finance','program-rankings']}

def cards(folder, records):
    # Render all cards offline in one browser process with the existing logo.
    logo = base64.b64encode((folder.parent/'shell-network-white.png').read_bytes()).decode()
    js = """
    const logo = new Image();
    logo.onload = () => {
      const out = [];
      for(const [category,title,description] of Object.values(CARDS)){
        const canvas=document.createElement('canvas');
        canvas.width=1200; canvas.height=630;
        const c=canvas.getContext('2d');
        c.fillStyle='#141c25';c.fillRect(0,0,1200,630);
        c.fillStyle='#c91739';c.fillRect(0,0,18,630);
        c.drawImage(logo,964,52,160,160);
        c.fillStyle='#ffd568';c.font='bold 28px sans-serif';c.fillText(category.toUpperCase(),76,99);
        function lines(str,font,y,width,dy){
          c.font=font;let line='';
          for(const word of str.split(' ')){
            if(c.measureText(line+word).width>width){c.fillText(line,76,y);line='';y+=dy}
            line+=word+' ';
          }
          c.fillText(line,76,y);return y;
        }
        c.fillStyle='white';
        const y=lines(title,'bold 72px sans-serif',211,880,81);
        c.fillStyle='#d9e3ee'; lines(description,'32px sans-serif',y+70,1020,43);
        c.fillStyle='#ff4961';c.fillRect(76,529,64,6);
        c.fillStyle='white';c.font='bold 30px sans-serif';c.fillText('Terrapinalytics',76,580);
        out.push(canvas.toDataURL().split(',')[1]);
      }
      document.body.textContent=JSON.stringify(out);
    };
    logo.src="data:image/png;base64,LOGO";
    """
    with tempfile.TemporaryDirectory() as work:
        path=Path(work)/'cards.html'
        path.write_text('<body><script>'+js.replace('CARDS',json.dumps(records)).replace('LOGO',logo)+'</script>')
        chrome=shutil.which('google-chrome') or shutil.which('chromium')
        output=subprocess.check_output([chrome,'--headless','--disable-gpu','--no-first-run','--user-data-dir='+work,
            '--virtual-time-budget=3000','--dump-dom',path.as_uri()],text=True,timeout=45,stderr=subprocess.DEVNULL)
        images=json.loads(output.split('<body>')[1].split('</body>')[0])
        assert len(records)==len(images)
        for key,png in zip(records,images):
            (folder/(key+'.png')).write_bytes(base64.b64decode(png))

def build(site):
    folder=site/'assets/experience'
    folder.mkdir(exist_ok=True)
    for ext in ['js','css']:
        shutil.copyfile('assets/experience/tools.'+ext,folder/('tools.'+ext))
    data={slug:(title,desc) for title,slug,desc in re.findall(
        r'\[([^\]]+)\]\(([\w-]+)\.qmd\) \[([^\]]+)\]',Path('projects/index.qmd').read_text())}
    data['coaching']=('2026 Coaching Carousel','Explore verified coaching changes, archived departure forecasts and reported buyouts.')
    records={}
    for i,group in enumerate(GROUPS):
        for slug in group.split():
            records[slug]=(['Football','Basketball','College athletics'][i],*data[slug])
    records.update(home=('College sports','Terrapinalytics','Explore college sports through data, economics and a Maryland perspective.'),
                   explore=('Terrapinalytics','Explore the dashboards','Compare schools, seasons, recruiting, officiating and athletic budgets in interactive dashboards.'),
                   about=('Terrapinalytics','About this project','How a Maryland fan turned years of college sports spreadsheets into interactive tools.'))
    cards(folder,records)
    for slug,(category,title,desc) in records.items():
        path={'home':'index.html','explore':'projects/index.html','about':'about.html'}.get(slug,'projects/'+slug+'.html')
        url=HOST+'/'+(path[:-10] if Path(path).name=='index.html' else path)
        page=site/path
        raw=page.read_text()
        frames=[(page.parent/unescape(x).split('?')[0]).resolve() for x in re.findall(r'<iframe\b[^>]*?src="([^"]+)"',raw) if x.startswith('../assets/')]
        dashboard=slug in data
        if dashboard:
            assert frames or slug=='maryland-basketball-live',slug
        for dest in [page,*frames]:
            s=dest.read_text()
            if '<!-- terrapin preview -->' in s:continue
            standalone=dest!=page
            meta=['<!-- terrapin preview -->',f'<link rel="canonical" href="{url}">']
            preview=HOST+'/assets/experience/'+slug+'.png'
            for k,v in [('description',desc),('og:type','website'),('og:title',title),('og:url',url),
                        ('og:description',desc),('og:site_name','Terrapinalytics'),('og:image',preview),
                        ('og:image:width','1200'),('og:image:height','630'),('og:image:alt',title),
                        ('twitter:card','summary_large_image'),('twitter:image',preview),
                        ('twitter:title',title),('twitter:description',desc)]:
                attr='property' if k.startswith('og:') else 'name'
                s=re.sub(r'<meta\s+[^>]*?'+attr+'="'+k+r'"[^>]*>', '',s,flags=re.I)
                meta.append(f'<meta {attr}="{k}" content="{escape(v)}">')
            if dashboard:
                if not standalone:
                    schema={'@context':'https://schema.org','@type':'WebApplication','name':title,
                        'description':desc,'url':url,'image':preview,'applicationCategory':'SportsApplication',
                        'operatingSystem':'Any','isAccessibleForFree':True}
                    meta.append('<script type="application/ld+json">'+json.dumps(schema)+'</script>')
                    group=next(g.split() for g in GROUPS if slug in g.split())
                    related=RELATED.get(slug,[k for k in group if k!=slug][:2])
                    links=''.join(f'<a href="{k}.html">{escape(data[k][0])}</a>' for k in related)
                    nav='<nav class="tp-related" aria-label="Related dashboards"><strong>Explore next</strong>'+links+'</nav>'
                    s=s.replace('</main>',nav+'</main>',1)
                mode='tool' if standalone else 'host' if frames else 'live'
                meta.extend(['<link rel="stylesheet" href="/assets/experience/tools.css?v=1">',
                    f'<script defer src="/assets/experience/tools.js?v=3" data-slug="{slug}" data-mode="{mode}" data-title="{escape(title)}"></script>'])
            dest.write_text(s.replace('</head>','\n'.join(meta)+'\n</head>',1))
    (site/'robots.txt').write_text('User-agent: *\nAllow: /\nSitemap: '+HOST+'/sitemap.xml\n') if not (site/'robots.txt').exists() else None
