"""Keep the standalone simulator and the garden homepage on the same markup."""
from pathlib import Path
import re
dist=Path(__file__).resolve().parents[1]/'dist'
source=(dist/'live.html').read_text()
standalone=re.search(r'<main id="main">\s*(.*?)\s*</main>',source,re.S).group(1)
standalone=standalone.replace('<header class="live-intro">','<div class="live-intro">').replace('</header>','</div>')
page=dist/'index.html'
s=page.read_text()
# The homepage owns the connected canvas; the standalone runner stays compact.
animation=re.search(r'<section id="original-animation".*?</section>',s,re.S)
if animation:
    s=s[:animation.start()]+s[animation.end():]
    settings='<section class="stage-grid live-grid">'
    assert standalone.count(settings)==1,'simulator settings markup changed'
    standalone=standalone.replace(settings,animation.group()+'\n'+settings,1)
    hint='<span>Start with the defaults, or change them below.</span>'
    assert standalone.count(hint)==1,'quick-run hint changed'
    standalone=standalone.replace(hint,'<a href="#live-setup">Adjust simulation settings</a>',1)
start='<!-- LIVE_SIMULATOR_START -->';end='<!-- LIVE_SIMULATOR_END -->'
embed=f'{start}\n<section id="simulator" aria-label="Interactive economic simulator">\n{standalone}\n</section>\n{end}'
if start in s:
    s=re.sub(re.escape(start)+r'.*?'+re.escape(end),lambda _:embed,s,count=1,flags=re.S)
else:
    needle='<section id="simulator"><h2>Interactive Economic Simulator</h2><p><a href="/live.html">Run a live simulation</a> with the original Python engine, or compare recorded results below.</p><h3>Recorded finance laboratory</h3>'
    assert s.count(needle)==1,'unexpected recorded lab markup'
    s=s.replace(needle,embed+'\n<section id="recorded"><h2>Recorded finance laboratory</h2>')
    s=s.replace('<link rel="stylesheet" href="theme.css">','<link rel="stylesheet" href="theme.css"><link rel="stylesheet" href="staging.css"><link rel="stylesheet" href="live.css"><link rel="stylesheet" href="garden-light.css">')
    assert '</body>' in s
    s=s.replace('</body>','<script src="/replay.js?v=1" defer></script><script src="/live.js?v=3" defer></script></body>')
    s=s.replace('<section id="results">','<section id="research-results">').replace('href="#results">Research and Results','href="#research-results">Research and Results')
page.write_text(s)
