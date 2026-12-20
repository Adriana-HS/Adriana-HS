"""Render the account's overview with Python 3.10+ and the built-in Actions token."""
import datetime as dt
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

QUERY = """
query Stats($login:String!, $start:DateTime!, $end:DateTime!) {
  user(login:$login) {
    createdAt
    contributionsCollection(from:$start,to:$end) {
      totalCommitContributions totalIssueContributions totalPullRequestContributions totalPullRequestReviewContributions
      contributionCalendar {
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(first:100,privacy:PUBLIC,ownerAffiliations:[OWNER],isFork:false) {
      pageInfo { hasNextPage }
      nodes {
        name stargazerCount
        languages(first:50,orderBy:{field:SIZE,direction:DESC}) {
          pageInfo { hasNextPage }
          edges { size node { name } }
        }
      }
    }
  }
}
"""
LEVELS = ['NONE','FIRST_QUARTILE','SECOND_QUARTILE','THIRD_QUARTILE','FOURTH_QUARTILE']

METRICS = ['totalCommitContributions','totalPullRequestReviewContributions',
           'totalIssueContributions','totalPullRequestContributions']
HISTORY = """query History($login:String!, $start:DateTime!, $end:DateTime!) {
  user(login:$login) {
    contributionsCollection(from:$start,to:$end) {
      totalCommitContributions totalIssueContributions
      totalPullRequestContributions totalPullRequestReviewContributions
    }
  }
}"""

def query(document,login,start,end):
    variables=dict(login=login,start=f'{start}T00:00:00Z',end=f'{end}T23:59:59Z')
    req=Request('https://api.github.com/graphql',
                json.dumps(dict(query=document,variables=variables)).encode(),
                headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],
                         'Content-Type':'application/json','User-Agent':'profile-activity'})
    with urlopen(req,timeout=40) as stream:
        reply=json.load(stream)
    if reply.get('errors'):
        raise RuntimeError('GraphQL returned errors. Keeping previous graphics.')
    return reply['data']['user']

def aggregate(user, past):
    periods=[user['contributionsCollection'],*past]
    return dict(since=int(user['createdAt'][:4]),
                stars=sum(r['stargazerCount'] for r in user['repositories']['nodes']),
                counts=[sum(int(block[key]) for block in periods) for key in METRICS])

def get_data(login,today):
    start=today.replace(month=1,day=1)
    user=query(QUERY,login,start,today)
    first_year=int(user['createdAt'][:4])
    past=[query(HISTORY,login,dt.date(y,1,1),dt.date(y,12,31))['contributionsCollection']
          for y in range(first_year,today.year)]
    days = {}
    for week in user['contributionsCollection']['contributionCalendar']['weeks']:
        for item in week['contributionDays']:
            date = dt.date.fromisoformat(item['date'])
            if start <= date <= today:
                days[date.isoformat()] = (item['contributionCount'], LEVELS.index(item['contributionLevel']))
    if len(days) != (today-start).days + 1:
        raise ValueError('Incomplete calendar')
    return days, user['repositories'], aggregate(user,past)

def langs(repository_page,login):
    if repository_page['pageInfo']['hasNextPage']:
        raise ValueError('Incomplete repository list')
    totals = Counter()
    repos = 0
    for r in repository_page['nodes']:
        if r['name'].casefold()==login.casefold():continue
        if r['languages'].get('pageInfo',{}).get('hasNextPage'):
            raise ValueError('Incomplete language list')
        repos+=1
        for item in r['languages']['edges']:
            totals[item['node']['name']]+=item['size']
    if not sum(totals.values()):raise ValueError('No language data')
    return totals,repos

def label(x,y,text,sz=16,c='#f8eafc',wt=500):
    return f'<text x="{x}" y="{y}" font-family="Arial,Helvetica,sans-serif" font-size="{sz}" fill="{c}" font-weight="{wt}">{escape(text)}</text>'

def overview(metrics,en,paint):
    counts=metrics['counts']
    total=sum(counts)
    star=metrics['stars']
    color=paint[-1]
    accent='#97e2d2' if color=='#ffdf96' else '#dbacff'
    panel='<path stroke="#503450" d="M26 223H893 M431 247V508"/>'
    heading=('Totals since ' if en else 'Totales desde ')+str(metrics['since'])
    panel+=label(26,266,heading,24,color,700)
    names=['Stars received' if en else 'Estrellas recibidas','Commits','Pull requests','Issues','Code reviews' if en else 'Revisiones de código']
    paths=['M12 1l3.4 7 7.6 1-5.5 5.4 1.3 7.6-6.8-3.6L5.2 22l1.3-7.6L1 9l7.6-1Z',
           'M1 12h6m10 0h6M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0Z',
           'M5 8v8M5 3a2.5 2.5 0 1 1 0 5 2.5 2.5 0 1 1 0-5ZM5 16a2.5 2.5 0 1 1 0 5 2.5 2.5 0 1 1 0-5ZM19 16a2.5 2.5 0 1 1 0 5 2.5 2.5 0 1 1 0-5ZM19 16V9q0-4-4-4h-4m3-3-3 3 3 3',
           'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v2',
           'M3 3h18v14H11l-5 4v-4H3ZM8 10l3 3 5-6']
    for i,(name,num) in enumerate(zip(names,[star,counts[0],counts[3],counts[2],counts[1]])):
        y=313+45*i
        panel+=f'<path d="{paths[i]}" transform="translate(28 {y-19})" stroke="{accent}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" fill="none"/>'
        panel+=label(68,y,name,20)+label(345,y,str(num),23,color,700)
    # Each radius represents its share of these four contribution types.
    cx,cy=671,375
    def diamond(r):return f'M{cx-r} {cy}l{r} {-r} {r} {r} {-r} {r}Z'
    for r in (26,52,78,104):
        panel+=f'<path d="{diamond(r)}" fill="none" stroke="#503555"/>'
    panel+='<path d="M567 375H775 M671 271V479" stroke="#936988" stroke-width="1.6"/>'
    shares=[v/max(1,total) for v in counts]
    points=[(cx+x*104*p,cy+y*104*p) for (x,y),p in zip([(-1,0),(0,-1),(1,0),(0,1)],shares)]
    coords=' '.join(f'{x:.2f},{y:.2f}' for x,y in points)
    panel+=f'<polygon points="{coords}" fill="{accent}" fill-opacity=".36" stroke="{accent}" stroke-width="2"/>'
    for x,y in points:
        panel+=f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4" fill="{accent}" stroke="#190f29"/>'
    labels=['Commits','Reviews' if en else 'Revisiones','Issues','Pull requests']
    for i,(x,y) in enumerate([(505,369),(671,250),(831,369),(671,509)]):
        pct=f'{shares[i]*100:.1f}%'
        if not en:pct=pct.replace('.',',')
        if i in (0,2):
            panel+=label(x,y,labels[i],17).replace('<text ','<text text-anchor="middle" ')
            panel+=label(x,y+24,pct,18,accent,700).replace('<text ','<text text-anchor="middle" ')
        else:
            panel+=label(x,y,labels[i]+' · '+pct,18,accent,600).replace('<text ','<text text-anchor="middle" ')
    return panel

def svg(login,days,repos,metrics,en=False):
    dates=sorted(dt.date.fromisoformat(s) for s in days)
    count=sum(n for n,_ in days.values())
    active=sum(n>0 for n,_ in days.values())
    first=dates[0]-dt.timedelta(days=(dates[0].weekday()+1)%7)
    title=f'{count} contributions' if en else f'{count} contribuciones'
    cap=f'{active} active days' if en else f'{active} días activos'
    d=dates[-1]
    months=('Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec' if en else 'Ene Feb Mar Abr May Jun Jul Ago Sep Oct Nov Dic').split()
    end=(f'Jan 1 – {months[d.month-1]} {d.day}, {d.year}' if en else f'1 ene – {d.day} {months[d.month-1].lower()} {d.year}')
    paint=['#33273f','#743d68','#ac5680','#ec828d','#ffdf96'] if login=='Adriana-HS' else ['#302744','#55448b','#8264c4','#bc99fa','#9be3dc']
    v='<rect width="920" height="785" fill="#190f29" rx="16"/>'
    v+=label(25,39,title,25,paint[-1],700)+label(342,38,cap,20)+label(688,37,end,19,'#dcc7de')
    for date in dates:
        _,level=days[date.isoformat()]
        x=27+16*((date-first).days//7)
        y=88+17*((date.weekday()+1)%7)
        if date.day==1:v+=label(x,76,months[date.month-1],16,'#d9c5e7')
        v+=f'<rect x="{x}" y="{y}" width="13" height="14" rx="3" fill="{paint[level]}"/>'
    v+=overview(metrics,en,paint)
    v+='<g transform="translate(0 314)">'
    totals,nrepos=langs(repos,login)
    overall=sum(totals.values())
    rows=totals.most_common(8)
    rest=overall-sum(n for _,n in rows)
    if rest:rows.append(('Other' if en else 'Otros',rest))
    v+='<path stroke="#503450" d="M26 223H893"/>'
    v+=label(26,262,'Languages by code size' if en else 'Lenguajes por tamaño del código',23,paint[-1],700)
    v+=label(641,261,f'{nrepos} public repositories' if en else f'{nrepos} repositorios públicos',18,'#dcc7de')
    palette=['#ffda8c','#ef83a1','#90e2d1','#bd9dff','#87b5ff','#e5a4d9','#c4ec90','#ffa885','#ae9eaf']
    left=27
    for i,(name,n) in enumerate(rows):
        width=866*n/overall
        color=palette[i]
        v+=f'<rect x="{left:.2f}" y="284" width="{width:.2f}" height="13" fill="{color}"/>'
        left+=width
        x,y=29+289*(i%3),340+48*(i//3)
        percent=f'{100*n/overall:.1f}%'
        if not en:percent=percent.replace('.',',')
        v+=f'<circle cx="{x+7}" cy="{y-7}" r="7" fill="{color}"/>'
        v+=label(x+26,y,name,18)+label(x+194,y,percent,18,color,700)
    result=f'<svg xmlns="http://www.w3.org/2000/svg" width="920" height="785" viewBox="0 0 920 785"><title>{title} · {end}</title>{v}</g></svg>'
    ET.fromstring(result)
    return result

def save(root,login,days,repos,metrics):
    for en in ([False,True] if (root/'README.en.md').exists() else [False]):
        target=root/'assets'/('activity.svg' if en else 'actividad.svg')
        target.write_text(svg(login,days,repos,metrics,en)+'\n',encoding='utf8')

if __name__=='__main__':
    login=os.environ['GITHUB_REPOSITORY_OWNER']
    today=dt.datetime.now(ZoneInfo('America/La_Paz')).date()
    save(Path.cwd(),login,*get_data(login,today))
