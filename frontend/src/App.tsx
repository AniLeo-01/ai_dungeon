import { useState, useCallback } from 'react';
import BuilderScreen    from './screens/BuilderScreen';
import GeneratingScreen from './screens/GeneratingScreen';
import GameScreen       from './screens/GameScreen';
import { startBuild, streamBuild, getGame } from './api/client';
import type { BuildRequest, GameData } from './api/client';

type Phase = 'builder' | 'generating' | 'game';

interface LogEntry { id: number; msg: string; level: string; }

export default function App() {
  const [phase,      setPhase]      = useState<Phase>('builder');
  const [sessionId,  setSessionId]  = useState('');
  const [logs,       setLogs]       = useState<LogEntry[]>([]);
  const [progress,   setProgress]   = useState(0);
  const [gameData,   setGameData]   = useState<GameData | null>(null);
  const [buildError, setBuildError] = useState('');

  const addLog = useCallback((msg: string, level = 'info') => {
    setLogs(prev => [...prev, { id: Date.now() + Math.random(), msg, level }]);
  }, []);

  const handleBuild = useCallback(async (req: BuildRequest) => {
    setBuildError('');
    setLogs([]);
    setProgress(0);
    setPhase('generating');

    let sid: string;
    try {
      const session = await startBuild(req);
      sid = session.id;
      setSessionId(sid);
    } catch (err) {
      setBuildError(String(err));
      setPhase('builder');
      return;
    }

    // Subscribe to SSE progress stream
    let sseFinished = false;
    const es = streamBuild(sid, async (event) => {
      if (event.error) {
        sseFinished = true;
        es.close();
        setBuildError(event.error);
        setPhase('builder');
        return;
      }
      if (event.done) {
        sseFinished = true;
        es.close();
        // Load compiled game data — retry up to 3 times
        for (let attempt = 0; attempt < 3; attempt++) {
          try {
            const data = await getGame(sid);
            setGameData(data);
            setPhase('game');
            return;
          } catch (err) {
            if (attempt < 2) {
              await new Promise(r => setTimeout(r, 1000 * (attempt + 1)));
            } else {
              setBuildError(`Failed to load game: ${err}`);
              setPhase('builder');
            }
          }
        }
        return;
      }
      if (event.message) addLog(event.message, event.level || 'info');
      if (event.progress) setProgress(event.progress);
    });

    es.onerror = () => {
      if (sseFinished) return;  // ignore errors after intentional close
      es.close();
      // Try to fetch game anyway — build may have completed
      getGame(sid).then(data => {
        setGameData(data);
        setPhase('game');
      }).catch(() => {
        setBuildError('Connection to build server lost. Please try again.');
        setPhase('builder');
      });
    };
  }, [addLog]);

  if (phase === 'builder')    return (
    <>
      {buildError && (
        <div style={{ background:'#200', color:'var(--red)', padding:'8px 16px',
                      fontFamily:'monospace', fontSize:12, borderBottom:'1px solid var(--red)' }}>
          ❌ {buildError}
        </div>
      )}
      <BuilderScreen onBuild={handleBuild} />
    </>
  );

  if (phase === 'generating') return <GeneratingScreen logs={logs} progress={progress} />;

  if (phase === 'game' && gameData) return <GameScreen sessionId={sessionId} initialData={gameData} />;

  return (
    <div style={{ background:'var(--bg)', height:'100vh', display:'flex', alignItems:'center',
                  justifyContent:'center', color:'var(--accent)', fontFamily:'monospace' }}>
      Loading…
    </div>
  );
}
