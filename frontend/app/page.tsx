const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
async function get(path: string) {
  try { const r = await fetch(`${API}${path}`, { next: { revalidate: 900 } }); return r.ok ? (await r.json()).items : []; }
  catch { return []; }
}
export default async function Home() {
  const [news, repos, models] = await Promise.all([get("/api/news"), get("/api/github"), get("/api/models")]);
  const Section = ({ title, items }: any) => (
    <section><h2>{title}</h2><div style={{display:"grid",gridTemplateColumns:"repeat(auto-fill,minmax(260px,1fr))",gap:14}}>
      {items.length ? items.slice(0,9).map((it:any,i:number)=>(
        <article key={i} style={{background:"#0d1b2e",border:"1px solid #1d3552",borderRadius:18,padding:16}}>
          <h3 style={{marginTop:0}}>{it.title ?? it.name}</h3>
          <p style={{color:"#9db4cc"}}>{it.description ?? it.task ?? ""}</p>
          {it.url && <a href={it.url} target="_blank" rel="noopener" style={{color:"#22d3ee"}}>المصدر الأصلي ↗</a>}
        </article>)) : <p style={{color:"#9db4cc"}}>تعذّر الجلب من المصدر الآن.</p>}
    </div></section>);
  return (<main style={{maxWidth:1180,margin:"auto",padding:20}}>
    <header><strong>AI &amp; TECH RADAR</strong><div style={{color:"#f5c542",letterSpacing:3,fontSize:12}}>YOUR WINDOW TO THE FUTURE</div></header>
    <h1>نافذتك العربية إلى مستقبل الذكاء الاصطناعي</h1>
    <Section title="📰 أحدث الأخبار" items={news} />
    <Section title="🐙 GitHub RADAR" items={repos} />
    <Section title="🧠 أحدث النماذج" items={models} />
    <footer style={{color:"#9db4cc",marginTop:40}}>AI &amp; TECH RADAR © عبدالله مصلح</footer>
  </main>);
}
