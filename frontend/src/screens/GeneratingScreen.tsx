import { useEffect, useRef } from 'react';

interface LogEntry { id: number; msg: string; level: string; }
interface Props { logs: LogEntry[]; progress: number; }

export default function GeneratingScreen({ logs, progress }: Props) {
  const logRef = useRef<HTMLDivElement>(null);
  useEffect(() => { logRef.current?.scrollTo(0, logRef.current.scrollHeight); }, [logs]);

  return (
    <div style={{ background:'var(--bg)', minHeight:'100vh', display:'flex', alignItems:'center',
                  justifyContent:'center', padding:20, flexDirection:'column' }}>
      <div style={{ width:'100%', maxWidth:600 }}>
        <div style={{ textAlign:'center', marginBottom:30 }}>
          <div style={{ fontSize:36, color:'var(--accent)', animation:'spin 2s linear infinite', display:'inline-block' }}>⚙</div>
          <h2 style={{ color:'#fff', fontSize:22, margin:'12px 0 4px', letterSpacing:3 }}>BUILDING YOUR WORLD</h2>
          <p style={{ color:'var(--muted)', fontSize:12 }}>smolagents pipeline running — 8 specialised AI agents…</p>
        </div>

        {/* Progress bar */}
        <div style={{ background:'var(--panel)', border:'1px solid var(--border)', height:10, marginBottom:6, overflow:'hidden' }}>
          <div style={{ height:'100%', background:'var(--accent)', width:`${progress}%`,
                        transition:'width 0.5s ease', boxShadow:'0 0 12px var(--accent)' }} />
        </div>
        <div style={{ textAlign:'right', color:'var(--accent)', fontSize:12, marginBottom:20 }}>{progress.toFixed(0)}%</div>

        {/* Log */}
        <div ref={logRef} style={{ background:'var(--panel)', border:'1px solid var(--border)',
                                    padding:16, height:300, overflowY:'auto',
                                    display:'flex', flexDirection:'column', gap:5 }}>
          {logs.map(e => (
            <div key={e.id} style={{
              fontSize:12, animation:'fadeIn .3s ease',
              color: e.level==='agent'   ? 'var(--purple)' :
                     e.level==='success' ? 'var(--accent)' :
                     e.level==='error'   ? 'var(--red)'    :
                     e.level==='warning' ? 'var(--gold)'   : 'var(--text)',
            }}>
              {e.level==='agent' && <span style={{ color:'var(--purple)' }}>▶ </span>}
              {e.msg}
            </div>
          ))}
          {progress < 100 && <div style={{ color:'var(--muted)', animation:'blink 1s infinite', fontSize:12 }}>█</div>}
        </div>

        {/* Agent legend */}
        <div style={{ display:'flex', flexWrap:'wrap', gap:6, marginTop:14 }}>
          {['World Builder','Story Writer','Character Designer','Item Forge','Scene Director','Game Logic','React UI','Assembler'].map((a,i) => (
            <span key={i} style={{ fontSize:10, color:'var(--muted)', border:'1px solid var(--border)',
                                   padding:'2px 8px', letterSpacing:1 }}>
              {i+1}. {a}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
