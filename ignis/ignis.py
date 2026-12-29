import json
import os, re, queue, tempfile, threading, uuid, zipfile, html
from pathlib import Path
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import requests
from bs4 import BeautifulSoup
from ebooklib import epub

LABEL = re.compile(r'(?:глав[аыу]?|chapter)\s*[№#]?\s*(\d+)(?:\s*[-–—]\s*(\d+))?(?:[.,:\s]*(?:часть|ч\.|part)\s*(\d+))?',re.I)
class Stopped(Exception): pass

def parse(link, tag):
    match = re.fullmatch(r'(?:https?://)?(?:www\.)?t\.me/(?:s/)?([A-Za-z][A-Za-z0-9_]+)/(\d+)/?(?:\?[^#]*)?',link.strip())
    tag = tag.strip().lstrip('#').casefold()
    if not match or not re.fullmatch(r'\w+',tag):
        raise ValueError('Введите ссылку вида https://t.me/канал/123 и один хештег.')
    return match[1],int(match[2]),tag

def build(link, tag, dest, stop, report, name='', imported=None):
    def check():
        if stop.is_set(): raise Stopped()
    def page(url, **params):
        for attempt in range(4):
            check()
            try:
                r=requests.get(url,params=params,timeout=(8,24))
                r.raise_for_status()
                return BeautifulSoup(r.content,'html.parser')
            except requests.RequestException as ex:
                if attempt==3: raise ValueError(f'Не удалось загрузить {url}: {ex}') from ex
                stop.wait(2**attempt)
    local={}
    if imported is None:
        channel, first, tag = parse(link,tag)
        base = 'https://t.me/s/'+channel
        def posts(s):
            return {int(p['data-post'].split('/')[-1]):p for p in s.select('[data-post]')}
        start=posts(page(base,before=first+1)).get(first)
        if start is None: raise ValueError('Начальный пост недоступен в публичной версии канала.')
        src=start.select_one('.tgme_widget_message_text')
        text=src.get_text(' ',strip=True) if src else ''
        match=re.search(r'[«“"]([^»”"]+)[»”"]',text)
        title=name.strip() or (match[1] if match else tag)
        latest=posts(page(base))
        if not latest: raise ValueError('Telegram не показал историю канала.')
        end=max(latest)
        pattern=re.compile(r'(?<!\w)#'+re.escape(tag)+r'(?!\w)',re.I)
        def scan(bounds):
            low,high=bounds
            cursor=high+1
            found=[]
            while cursor>low:
                batch=posts(page(base,before=cursor))
                if not batch or min(batch)>=cursor: raise ValueError(f'Не удалось проверить историю около поста {cursor}. Попробуйте ещё раз.')
                for num,p in batch.items():
                    if not low<=num<cursor: continue
                    body=p.select_one('.tgme_widget_message_text')
                    if body is None or not pattern.search(body.get_text(' ',strip=True)): continue
                    for a in body.select('a[href]'):
                        label=' '.join(a.stripped_strings)
                        m=LABEL.search(label)
                        if m:
                            found.append((num, int(m[1]),int(m[2] or m[1]),int(m[3] or 0),label,a['href']))
                cursor=min(batch)
            return found
        ranges=[(i,min(i+249,end)) for i in range(first,end+1,250)]
        hits=[]
        with ThreadPoolExecutor(8) as pool:
            jobs=[pool.submit(scan,r) for r in ranges]
            for i,f in enumerate(as_completed(jobs),1):
                hits.extend(f.result());report(f'Поиск публикаций по #{tag}',i,len(jobs))
    else:
        data=json.loads(Path(imported).read_text(encoding='utf-8-sig'))
        if data.get('format')!='ignis-1': raise ValueError('Неизвестный формат файла Игниса.')
        title=name.strip() or data['tag'].lstrip('#')
        hits=[]
        for i,entry in enumerate(data['entries']):
            label=entry['label']
            m=LABEL.search(label)
            if not m: raise ValueError('Отсутствует номер главы: '+label)
            url=entry.get('url')
            if url is None:
                url=f'local:{i}'
                local[url]=entry['text']
            elif urlsplit(url).scheme!='https' or urlsplit(url).hostname not in ('telegra.ph','te.legra.ph','graph.org'):
                raise ValueError('Неподдерживаемая ссылка: '+url)
            hits.append((i,int(m[1]),int(m[2] or m[1]),int(m[3] or 0),label,url))
    unique={}
    for num,n,last,part,label,url in sorted(hits):
        if url not in local and urlsplit(url).hostname not in ('telegra.ph','te.legra.ph','graph.org'):
            raise ValueError(f'Для «{label}» найден неподдерживаемый источник: {url}')
        unique[n,last,part]=(label,url)
    if not unique: raise ValueError('По этому хештегу не найдено ссылок с подписями «Глава …». Проверьте хештег и начальный пост.')
    keys=sorted(unique)
    def download(k):
        label,url=unique[k]
        check()
        if url in local:
            return '<h1>'+html.escape(label)+'</h1>'+''.join('<p>'+html.escape(line)+'</p>' for line in local[url].splitlines() if line.strip())
        article=page(url).select_one('article')
        if not article: raise ValueError(f'На странице «{label}» нет текста: {url}')
        for br in article.select('br'): br.replace_with('\n')
        paragraphs=[]
        for p in article.select('p,blockquote,h3,h4,li,pre'):
            if p.find(['p','li','blockquote']): continue
            line=p.get_text().strip()
            if line and not re.search(r'Поддержать канал и помочь|^\s*(?:\d[\s-]*){15,16}',line,re.I):
                paragraphs.append('<p>'+html.escape(line).replace('\n','<br/>')+'</p>')
        if not paragraphs: raise ValueError(f'Пустая глава: {url}')
        return '<h1>'+html.escape(label)+'</h1>'+''.join(paragraphs)
    bodies={}
    with ThreadPoolExecutor(6) as pool:
        jobs={pool.submit(download,k):k for k in keys}
        for i,f in enumerate(as_completed(jobs),1):
            bodies[jobs[f]]=f.result();report('Загрузка глав',i,len(keys))
    check()
    book=epub.EpubBook();book.set_identifier(str(uuid.uuid4()));book.set_title(title);book.set_language('ru')
    chapters=[]
    for i,k in enumerate(keys):
        entry=epub.EpubHtml(title=unique[k][0],file_name=f'ch-{i+1}.xhtml',lang='ru')
        entry.content=bodies[k];book.add_item(entry);chapters.append(entry)
    book.toc=chapters;book.spine=['nav',*chapters];book.add_item(epub.EpubNav());book.add_item(epub.EpubNcx())
    with tempfile.NamedTemporaryFile(dir=Path(dest).parent,delete=False) as f: temp=f.name
    try:
        epub.write_epub(temp,book)
        with zipfile.ZipFile(temp) as z:
            if z.testzip(): raise ValueError('Ошибка при проверке EPUB.')
        check();os.replace(temp,dest)
    finally: Path(temp).unlink(missing_ok=True)
    nums={i for a,b,_ in keys for i in range(a,b+1)}
    missing=sorted(set(range(min(nums),max(nums)+1))-nums)
    return f'Сохранено глав: {len(nums)} · Разделов: {len(keys)}'+ ('\nПропуски в нумерации: '+', '.join(map(str,missing)) if missing else '')

def main():
    root=tk.Tk();root.title('Игнис');root.geometry('640x490');root.minsize(555,475)
    outer=ttk.Frame(root,padding=(28,20));outer.pack(fill='both',expand=True)
    ttk.Label(outer,text='Игнис',font=('Segoe UI',24,'bold')).pack(anchor='w')
    ttk.Label(outer,text='Главы из публичного канала или открытой вкладки Telegram Web').pack(anchor='w',pady=(0,14))
    fields=[]
    for caption in ('Ссылка на начальный пост','Хештег новеллы','Название книги (необязательно)'):
        ttk.Label(outer,text=caption).pack(anchor='w')
        field=ttk.Entry(outer,font=('Segoe UI',11));field.pack(fill='x',pady=(3,9));fields.append(field)
        menu=tk.Menu(root,tearoff=False);menu.add_command(label='Вставить',command=lambda e=field:e.event_generate('<<Paste>>'))
        field.bind('<Button-3>',lambda ev,m=menu:m.tk_popup(ev.x_root,ev.y_root))
    fields[0].focus_set()
    status=tk.StringVar(value='Поиск начнётся с указанного поста.')
    ttk.Label(outer,textvariable=status,wraplength=540).pack(anchor='w',pady=(6,4))
    bar=ttk.Progressbar(outer);bar.pack(fill='x',pady=(0,12))
    row=ttk.Frame(outer);row.pack(fill='x')
    events=queue.Queue();stop=threading.Event();result=[None];active=[False]
    def launch(imported=None):
        values=[e.get().strip() for e in fields]
        try: tag=Path(imported).stem if imported else parse(*values[:2])[2]
        except ValueError as ex: messagebox.showerror('Игнис',str(ex));return
        dest=filedialog.asksaveasfilename(title='Сохранить книгу',initialfile=re.sub(r'[<>:"/\\|?*]','_',values[2] or tag)+'.epub',defaultextension='.epub',filetypes=[('Электронная книга','*.epub')])
        if not dest:return
        browserfile.configure(state='disabled');stop.clear();active[0]=True;run.configure(state='disabled');cancel.configure(state='normal');openfile.configure(state='disabled')
        for e in fields:e.configure(state='disabled')
        status.set('Читаю начальный пост…');bar.configure(value=0)
        def worker():
            try:
                msg=build(*values[:2],dest,stop,lambda *v:events.put(('progress',v)),values[2],imported)
                events.put(('done',(dest,msg)))
            except Stopped: events.put(('stop',None))
            except Exception as ex: events.put(('error',str(ex)))
        threading.Thread(target=worker,daemon=True).start()
    def poll():
        while not events.empty():
            mode,data=events.get()
            if mode=='progress':
                msg,i,total=data;status.set(f'{msg} · {i} из {total}');bar.configure(value=100*i/total);continue
            browserfile.configure(state='normal');active[0]=False;run.configure(state='normal');cancel.configure(state='disabled')
            for e in fields:e.configure(state='normal')
            if mode=='done':
                result[0],msg=data;status.set(msg);openfile.configure(state='normal')
            elif mode=='error':status.set('Сборка прервана');messagebox.showerror('Игнис',data)
            else:status.set('Сборка отменена')
        root.after(150,poll)
    run=ttk.Button(row,text='Собрать EPUB…',command=launch);run.pack(side='left')
    cancel=ttk.Button(row,text='Отменить',state='disabled',command=stop.set);cancel.pack(side='left',padx=8)
    openfile=ttk.Button(row,text='Открыть книгу',state='disabled',command=lambda:os.startfile(result[0]));openfile.pack(side='right')
    def load_browser():
        file=filedialog.askopenfilename(title='Открыть сбор из Telegram Web',filetypes=[('Сбор Игниса','*.ignis')])
        if file:launch(file)
    browserfile=ttk.Button(outer,text='Открыть .ignis из браузера…',command=load_browser)
    browserfile.pack(anchor='w',pady=(10,0))
    def close():
        if not active[0] or messagebox.askyesno('Игнис','Прервать сборку и закрыть приложение?'):
            stop.set();root.destroy()
    root.protocol('WM_DELETE_WINDOW',close);poll();root.mainloop()
if __name__=='__main__':main()
