import { useState } from 'react';
import type { BuildRequest, CustomHeroStats } from '../api/client';
import { generateHeroClass } from '../api/client';

const RPG_TYPES = ['Fantasy RPG','Sci-Fi RPG','Post-Apocalyptic','Cyberpunk RPG','Medieval RPG','Horror RPG'];

type HeroMode = 'preset' | 'custom' | 'ai';

const PRESET_CLASSES = ['warrior', 'mage', 'rogue'] as const;
const PRESET_INFO: Record<string, { label: string; color: string; attack: number; defense: number; hp: number; mp: number }> = {
  warrior: { label: 'STR+3 DEF+2', color: '#4ade80', attack: 18, defense: 12, hp: 100, mp: 30 },
  mage:    { label: 'INT+3 MP+2',  color: '#a855f7', attack: 12, defense: 6,  hp: 70,  mp: 100 },
  rogue:   { label: 'AGI+3 LCK+2', color: '#fbbf24', attack: 15, defense: 9,  hp: 85,  mp: 50 },
};

const STAT_LIMITS = { attack: { min: 5, max: 30 }, defense: { min: 3, max: 25 }, hp: { min: 50, max: 150 }, mp: { min: 10, max: 120 } };

interface Props { onBuild: (req: BuildRequest) => void; }

export default function BuilderScreen({ onBuild }: Props) {
  const [rpgType,    setRpgType]    = useState('');
  const [storyboard, setStoryboard] = useState('');
  const [heroName,   setHeroName]   = useState('');

  // Hero creation mode
  const [heroMode, setHeroMode] = useState<HeroMode>('preset');

  // Preset mode
  const [heroClass,  setHeroClass]  = useState<string>('warrior');

  // Custom mode
  const [customClassName, setCustomClassName] = useState('');
  const [customColor, setCustomColor] = useState('#4ade80');
  const [customStats, setCustomStats] = useState<CustomHeroStats>({ attack: 15, defense: 10, hp: 100, mp: 50 });

  // AI mode
  const [aiGenerating, setAiGenerating] = useState(false);
  const [aiClass, setAiClass] = useState<{ className: string; color: string; attack: number; defense: number; hp: number; mp: number; label: string } | null>(null);

  const ready = rpgType.trim() && heroName.trim() && (
    heroMode === 'preset' ||
    (heroMode === 'custom' && customClassName.trim()) ||
    (heroMode === 'ai' && aiClass !== null)
  );

  const handleAiGenerate = async () => {
    setAiGenerating(true);
    setAiClass(null);
    try {
      const result = await generateHeroClass(rpgType || 'Fantasy RPG');
      setAiClass(result);
    } catch {
      setAiClass(null);
    } finally {
      setAiGenerating(false);
    }
  };

  const handleBuild = () => {
    if (!ready) return;
    let finalClass: string;
    let finalStats: CustomHeroStats | undefined;

    if (heroMode === 'preset') {
      finalClass = heroClass;
    } else if (heroMode === 'custom') {
      finalClass = customClassName;
      finalStats = customStats;
    } else {
      finalClass = aiClass!.className;
      finalStats = { attack: aiClass!.attack, defense: aiClass!.defense, hp: aiClass!.hp, mp: aiClass!.mp };
    }

    onBuild({ rpgType, storyboard, heroName, heroClass: finalClass, customStats: finalStats });
  };

  return (
    <div style={{ background:'var(--bg)', minHeight:'100vh', padding:'20px' }}>
      {/* Header */}
      <header style={{ textAlign:'center', marginBottom:40 }}>
        <div style={{ color:'var(--accent)', fontSize:11, letterSpacing:6, marginBottom:8 }}>◈ AI POWERED ◈</div>
        <h1 style={{ fontSize:48, fontWeight:'bold', color:'#fff', letterSpacing:4, margin:0, textShadow:'0 0 30px #4ade8066' }}>
          DUNGEON<span style={{ color:'var(--accent)' }}>FORGE</span>
        </h1>
        <p style={{ color:'var(--muted)', fontSize:12, letterSpacing:3, marginTop:6 }}>
          AI RPG GAME BUILDER · smolagents + FastAPI + PostgreSQL
        </p>
        {/* Floating pixel sprites */}
        <div style={{ display:'flex', justifyContent:'center', gap:32, marginTop:24, animation:'float 3s ease-in-out infinite' }}>
          {PRESET_CLASSES.map(cls => (
            <div key={cls} style={{ textAlign:'center' }}>
              <PixelHero cls={cls} size={5} />
              <div style={{ fontSize:10, color:'var(--muted)', textTransform:'uppercase', letterSpacing:2, marginTop:6 }}>{cls}</div>
            </div>
          ))}
        </div>
      </header>

      <div style={{ maxWidth:700, margin:'0 auto', display:'flex', flexDirection:'column', gap:20 }}>
        {/* Step 1 */}
        <Card label="◈ STEP 1: CHOOSE YOUR WORLD TYPE">
          <div style={{ display:'flex', flexWrap:'wrap', gap:8, marginBottom:12 }}>
            {RPG_TYPES.map(t => (
              <button key={t} className={`setting-btn${rpgType===t?' active':''}`} onClick={() => setRpgType(t)}>{t}</button>
            ))}
          </div>
          <textarea className="rpg-input" rows={1} placeholder="Or type your own RPG type..."
            value={rpgType} onChange={e => setRpgType(e.target.value)} />
        </Card>

        {/* Step 2 */}
        <Card label="◈ STEP 2: WRITE YOUR STORYBOARD">
          <textarea className="rpg-input" rows={4}
            placeholder="Describe your story premise… (e.g. 'A lone warrior must retrieve the Crystal of Dawn from the Shadow Lord who has plunged the kingdom into eternal darkness')"
            value={storyboard} onChange={e => setStoryboard(e.target.value)} />
        </Card>

        {/* Step 3 */}
        <Card label="◈ STEP 3: CREATE YOUR HERO">
          <input className="rpg-input" style={{ marginBottom:14 }} placeholder="Hero name…"
            value={heroName} onChange={e => setHeroName(e.target.value)} />

          {/* Mode tabs */}
          <div style={{ display:'flex', gap:8, marginBottom:16 }}>
            {([['preset','PRESET CLASS'],['custom','CUSTOM CLASS'],['ai','AI GENERATE']] as const).map(([mode, label]) => (
              <button key={mode}
                className={`setting-btn${heroMode===mode?' active':''}`}
                onClick={() => setHeroMode(mode as HeroMode)}>
                {label}
              </button>
            ))}
          </div>

          {/* Preset mode */}
          {heroMode === 'preset' && (
            <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr 1fr', gap:10 }}>
              {PRESET_CLASSES.map(cls => (
                <button key={cls} className={`class-btn${heroClass===cls?' active':''}`}
                  style={heroClass===cls ? { borderColor: PRESET_INFO[cls].color, color: PRESET_INFO[cls].color } : {}}
                  onClick={() => setHeroClass(cls)}>
                  <div style={{ display:'flex', justifyContent:'center', marginBottom:8 }}>
                    <PixelHero cls={cls} size={4} active={heroClass===cls} />
                  </div>
                  <div style={{ fontSize:12, textTransform:'uppercase', letterSpacing:2 }}>{cls}</div>
                  <div style={{ fontSize:10, color:'var(--muted)', marginTop:4 }}>{PRESET_INFO[cls].label}</div>
                  <div style={{ fontSize:9, color:'var(--muted)', marginTop:4 }}>
                    ATK {PRESET_INFO[cls].attack} · DEF {PRESET_INFO[cls].defense} · HP {PRESET_INFO[cls].hp} · MP {PRESET_INFO[cls].mp}
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Custom mode */}
          {heroMode === 'custom' && (
            <div style={{ display:'flex', flexDirection:'column', gap:12 }}>
              <div style={{ display:'flex', gap:10, alignItems:'center' }}>
                <input className="rpg-input" style={{ flex:1 }} placeholder="Class name (e.g. Paladin, Necromancer, Samurai)…"
                  value={customClassName} onChange={e => setCustomClassName(e.target.value)} />
                <input type="color" value={customColor} onChange={e => setCustomColor(e.target.value)}
                  style={{ width:40, height:40, border:'1px solid var(--border)', background:'var(--bg)', cursor:'pointer', padding:2 }}
                  title="Class color" />
              </div>

              <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:10 }}>
                {(Object.keys(STAT_LIMITS) as Array<keyof typeof STAT_LIMITS>).map(stat => (
                  <div key={stat} style={{ border:'1px solid var(--border)', padding:10, background:'var(--bg)' }}>
                    <div style={{ display:'flex', justifyContent:'space-between', marginBottom:6 }}>
                      <span style={{ fontSize:11, textTransform:'uppercase', letterSpacing:2, color:'var(--muted)' }}>{stat}</span>
                      <span style={{ fontSize:13, color: customColor, fontWeight:'bold' }}>{customStats[stat]}</span>
                    </div>
                    <input type="range" min={STAT_LIMITS[stat].min} max={STAT_LIMITS[stat].max}
                      value={customStats[stat]}
                      onChange={e => setCustomStats(prev => ({ ...prev, [stat]: parseInt(e.target.value) }))}
                      style={{ width:'100%', accentColor: customColor }} />
                    <div style={{ display:'flex', justifyContent:'space-between', fontSize:9, color:'var(--muted)' }}>
                      <span>{STAT_LIMITS[stat].min}</span><span>{STAT_LIMITS[stat].max}</span>
                    </div>
                  </div>
                ))}
              </div>

              {customClassName && (
                <div style={{ border:'1px solid var(--border)', padding:12, background:'var(--panel)', textAlign:'center' }}>
                  <PixelHero cls="warrior" size={4} active color={customColor} />
                  <div style={{ fontSize:12, textTransform:'uppercase', letterSpacing:2, color: customColor, marginTop:8 }}>
                    {customClassName}
                  </div>
                  <div style={{ fontSize:9, color:'var(--muted)', marginTop:4 }}>
                    ATK {customStats.attack} · DEF {customStats.defense} · HP {customStats.hp} · MP {customStats.mp}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* AI Generate mode */}
          {heroMode === 'ai' && (
            <div style={{ display:'flex', flexDirection:'column', gap:12 }}>
              <div style={{ fontSize:11, color:'var(--muted)', lineHeight:1.6 }}>
                Let AI create a unique hero class tailored to your world type. The class, stats, and color will be generated to match the theme.
              </div>
              <button className="rpg-btn" onClick={handleAiGenerate}
                disabled={aiGenerating}
                style={{ alignSelf:'center' }}>
                {aiGenerating ? '◈ GENERATING…' : '◈ GENERATE CLASS'}
              </button>

              {aiGenerating && (
                <div style={{ textAlign:'center', color:'var(--accent)', fontSize:11, animation:'pulse 1.5s infinite' }}>
                  AI is forging a unique class…
                </div>
              )}

              {aiClass && !aiGenerating && (
                <div style={{ border:'2px solid ' + aiClass.color, padding:16, background:'var(--panel)', textAlign:'center',
                              animation:'fadeIn 0.3s ease-out' }}>
                  <PixelHero cls="warrior" size={5} active color={aiClass.color} />
                  <div style={{ fontSize:16, textTransform:'uppercase', letterSpacing:3, color: aiClass.color, marginTop:10, fontWeight:'bold' }}>
                    {aiClass.className}
                  </div>
                  <div style={{ fontSize:10, color:'var(--muted)', marginTop:6 }}>{aiClass.label}</div>
                  <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr 1fr 1fr', gap:8, marginTop:12 }}>
                    {([['ATK', aiClass.attack],['DEF', aiClass.defense],['HP', aiClass.hp],['MP', aiClass.mp]] as const).map(([l,v]) => (
                      <div key={l} style={{ border:'1px solid var(--border)', padding:'6px 4px', background:'var(--bg)' }}>
                        <div style={{ fontSize:9, color:'var(--muted)', letterSpacing:1 }}>{l}</div>
                        <div style={{ fontSize:14, color: aiClass.color, fontWeight:'bold' }}>{v}</div>
                      </div>
                    ))}
                  </div>
                  <button className="setting-btn" style={{ marginTop:12, fontSize:10 }} onClick={handleAiGenerate}>
                    ↻ REGENERATE
                  </button>
                </div>
              )}
            </div>
          )}
        </Card>

        {/* Launch */}
        <div style={{ textAlign:'center', paddingBottom:32 }}>
          <button className={`rpg-btn${ready?' pulsing':''}`} disabled={!ready} onClick={handleBuild}>
            ▶ FORGE YOUR WORLD
          </button>
          {!ready && <div style={{ color:'var(--muted)', fontSize:11, marginTop:8 }}>Fill in world type and hero name to begin</div>}
        </div>
      </div>
    </div>
  );
}

function Card({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div style={{ border:'1px solid var(--border)', padding:20, background:'var(--panel)' }}>
      <div style={{ color:'var(--accent)', fontSize:11, letterSpacing:3, marginBottom:12 }}>{label}</div>
      {children}
    </div>
  );
}

function PixelHero({ cls, size, active, color: colorOverride }: { cls: string; size: number; active?: boolean; color?: string }) {
  const colors: Record<string,string> = { warrior:'#4ade80', mage:'#a855f7', rogue:'#fbbf24' };
  const patterns: Record<string,string[]> = {
    warrior:['00111100','01111110','00111100','01011010','11111111','01011010','01000010','01100110'],
    mage:   ['00111100','01111110','00111100','01111010','11101111','01111010','01100010','01100110'],
    rogue:  ['00111100','01111110','00111100','01111010','01111110','00111100','01000010','11100111'],
  };
  const color  = colorOverride || (active !== false ? colors[cls] : '#374151');
  const pattern = patterns[cls] || patterns.warrior;
  return (
    <div style={{ display:'inline-block', imageRendering:'pixelated', animation:'idleAnim 1s steps(2) infinite' }}>
      {pattern.map((row, y) => (
        <div key={y} style={{ display:'flex' }}>
          {row.split('').map((px, x) => (
            <div key={x} style={{ width:size, height:size, backgroundColor: px==='1' ? color : 'transparent' }} />
          ))}
        </div>
      ))}
    </div>
  );
}
