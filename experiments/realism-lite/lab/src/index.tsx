import { ButtonItem, PanelSection, PanelSectionRow, ToggleField, staticClasses } from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useState, useEffect } from "react";
import { FaFlask } from "react-icons/fa";

type Session = { app_id: number; duration_s: number; sample_count: number; fps_from_mean: number | null; recent_fps: number | null; p95_ms_upper_bin: number | null; over_50ms: number };
type Status = { recording: boolean; session: Session | null; error: string | null; saved: number; effect: string; upload: string; sync_count:number; sync_error:string|null; hardware:Record<string,number>; image_analysis:boolean; graphics:{display:{hdr_supported?:boolean;vrr_supported?:boolean;supported_refresh_hz?:number[]};image_samples:number;bridge_samples:number;catalog_count:number;latest_adapter:{api?:string;output_width?:number;output_height?:number;color_encoding?:string;depth_candidate_bound?:boolean;depth_candidate_width?:number;depth_candidate_height?:number;producer?:string}|null;error:string|null} };
const status = callable<[],Status>("status");
const setRecording = callable<[enabled:boolean],Status>("set_recording");
const exportReports = callable<[],string>("export_reports");
const configureUpload=callable<[repo:string,token:string],{ok:boolean;error?:string}>("configure_upload");
const disableUpload=callable<[],boolean>("disable_upload");
const setImageAnalysis=callable<[enabled:boolean],Status>("set_image_analysis");
const adapterLaunch=callable<[],string>("adapter_launch_option");
const markIssue=callable<[kind:string],boolean>("mark_issue");
function Content() {
  const [s,setS]=useState<Status|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [report,setReport]=useState("");
  const [repo,setRepo]=useState("");const [token,setToken]=useState("");const [setup,setSetup]=useState(false);const [syncBusy,setSyncBusy]=useState(false);
  useEffect(()=>{
    let mounted=true;
    const refresh=async()=>{try{const next=await status();if(mounted){setS(next);setError("");}}catch{if(mounted)setError("Backend nicht erreichbar");}};
    void refresh();const timer=setInterval(()=>void refresh(),2000);
    return ()=>{mounted=false;clearInterval(timer);};
  },[]);
  const toggle=async(v:boolean)=>{setBusy(true);try{setS(await setRecording(v));}catch{setError("Aufzeichnung konnte nicht geändert werden");}finally{setBusy(false);}};
  const exportNow=async()=>{try{const result=await exportReports();setReport(result);try{await navigator.clipboard.writeText(result);toaster.toast({title:"DeckBild Lab",body:"Bericht kopiert"});}catch{toaster.toast({title:"DeckBild Lab",body:"Bericht lokal verfügbar; Zwischenablage nicht unterstützt"});}}catch{setError("Export fehlgeschlagen");}};
  const connect=async()=>{setSyncBusy(true);try{const result=await configureUpload(repo.trim(),token.trim());setToken("");if(result.ok){setSetup(false);setS(await status());}else setError(result.error??"Verbindung fehlgeschlagen");}catch{setToken("");setError("Verbindung fehlgeschlagen");}finally{setSyncBusy(false);}};
  const disconnect=async()=>{setSyncBusy(true);try{await disableUpload();setS(await status());}catch{setError("Deaktivierung fehlgeschlagen");}finally{setSyncBusy(false);}};
  const t=s?.session;
  const a=s?.graphics?.latest_adapter;
  const [launch,setLaunch]=useState("");
  const copyLaunch=async()=>{try{const v=await adapterLaunch();setLaunch(v);try{await navigator.clipboard.writeText(v);}catch{}}catch{setError("Adapterpfad nicht verfügbar");}};
  return <>
    <PanelSection title="Datensammlung">
      <PanelSectionRow><ToggleField label="Automatische Aufzeichnung (auch nach Neustart)" checked={s?.recording??false} disabled={busy||!s} onChange={v=>void toggle(v)}/></PanelSectionRow>
      <PanelSectionRow><div>{error||s?.error||(s?.recording?(t?"Aufzeichnung läuft":"Warte auf fokussiertes Spiel"):"Aus")}</div></PanelSectionRow>
      <PanelSectionRow><div>Steam-App: {t?.app_id??"–"} · {t?.duration_s??0} s<br/>FPS aus Messwerten: {t?.recent_fps??"–"}<br/>P95-Frametime (1-ms-Klasse): {t?.p95_ms_upper_bin??"–"}<br/>Messwerte: {t?.sample_count??0} · über 50 ms: {t?.over_50ms??0}</div></PanelSectionRow>
      <PanelSectionRow><div>GPU: {s?.hardware?.gpu_busy_pct??"–"} % · {s?.hardware?.gpu_clock_mhz??"–"} MHz · {s?.hardware?.gpu_temp_c??"–"} °C<br/>CPU: {s?.hardware?.cpu_busy_pct??"–"} % · RAM: {s?.hardware?.ram_used_mib??"–"} MiB<br/>Nicht verfügbare Sensoren bleiben leer.</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem disabled={!t} onClick={()=>void markIssue('stutter')}>Ruckler markieren</ButtonItem></PanelSectionRow>
      <PanelSectionRow><ButtonItem disabled={!t} onClick={()=>void markIssue('visual_issue')}>Bildfehler markieren</ButtonItem></PanelSectionRow>
      <PanelSectionRow><div>Lokale Berichte: {s?.saved??0}. {s?.upload==="private_github"?"Private Übertragung aktiv":"Nur lokal"}</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>void exportNow()}>Berichte anzeigen / kopieren</ButtonItem></PanelSectionRow>
      {report&&<PanelSectionRow><textarea aria-label="JSON-Bericht" readOnly value={report} style={{width:"100%",height:120}}/></PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Private Datenübertragung">
      <PanelSectionRow><div>{s?.upload==="private_github"?`Aktiv · ${s.sync_count} bestätigt`:"Aus"} {s?.sync_error??""}</div></PanelSectionRow>
      {s?.upload==="private_github"?<PanelSectionRow><ButtonItem disabled={syncBusy} onClick={()=>void disconnect()}>Übertragung deaktivieren und Token entfernen</ButtonItem></PanelSectionRow>:<PanelSectionRow><ButtonItem onClick={()=>setSetup(!setup)}>Privates GitHub-Repository verbinden</ButtonItem></PanelSectionRow>}
      {setup&&<>
        <PanelSectionRow><div>Nur privates Repository. App-ID, Zeit und zusammengefasste Performance- und Hardware-Daten in 10-Minuten-Abschnitten (auch vorhandene Berichte) werden übertragen. Kein öffentliches Repository.</div></PanelSectionRow>
        <PanelSectionRow><input aria-label="Repository" placeholder="owner/repo" value={repo} onChange={e=>setRepo(e.target.value)} style={{width:"100%"}}/></PanelSectionRow>
        <PanelSectionRow><input aria-label="GitHub Token" type="password" autoComplete="off" placeholder="Fine-grained Token" value={token} onChange={e=>setToken(e.target.value)} style={{width:"100%"}}/></PanelSectionRow>
        <PanelSectionRow><ButtonItem disabled={syncBusy||!repo||!token} onClick={()=>void connect()}>Private Übertragung ausdrücklich aktivieren</ButtonItem></PanelSectionRow>
      </>}
    </PanelSection>
    <PanelSection title="Grafikdiagnose">
      <PanelSectionRow><div>HDR-fähig: {s?.graphics?.display?.hdr_supported===undefined?"–":s.graphics.display.hdr_supported?"Ja":"Nein"} · VRR-fähig: {s?.graphics?.display?.vrr_supported===undefined?"–":s.graphics.display.vrr_supported?"Ja":"Nein"}<br/>Unterstützte Hz: {s?.graphics?.display?.supported_refresh_hz?.join(", ")||"–"}</div></PanelSectionRow>
      <PanelSectionRow><ToggleField label="Optionale Bildanalyse" checked={s?.image_analysis??false} disabled={!s} onChange={async v=>{try{setS(await setImageAnalysis(v));}catch{setError("Bildanalyse konnte nicht geändert werden");}}}/></PanelSectionRow>
      <PanelSectionRow><div>Alle zwei Minuten temporäre Spielbildaufnahme; nur Farb-, Helligkeits- und Kantenstatistik. Keine Bilddatei im Bericht. Kann kurz Leistung kosten. {s?.graphics?.error??""}</div></PanelSectionRow>
      <PanelSectionRow><div>Bildproben: {s?.graphics?.image_samples??0} · Renderadapter-Proben: {s?.graphics?.bridge_samples??0}<br/>Tiefen-, Bewegungs- und Materialdaten benötigen passende Spieladapter.</div></PanelSectionRow>
      <PanelSectionRow><div>Renderadapter: {a?.producer??"Keine Daten"} · {a?.api??"–"}<br/>Ausgabe: {a?.output_width??"–"} × {a?.output_height??"–"} · Farbraum: {a?.color_encoding??"–"}<br/>Texturgruppen: {s?.graphics?.catalog_count??0}<br/>Tiefenkandidat: {a?.depth_candidate_bound===undefined?"–":a.depth_candidate_bound?`${a.depth_candidate_width} × ${a.depth_candidate_height} (unbestätigt)`:"Nicht beobachtet"}</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem onClick={()=>void copyLaunch()}>Adapterpfad / Startoption kopieren</ButtonItem></PanelSectionRow>
      {launch&&<PanelSectionRow><textarea aria-label="Adapter-Startoption" readOnly value={launch} style={{width:"100%",height:75}}/></PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Realism – Experimental">
      <PanelSectionRow><div>Bildverarbeitung noch nicht im Spiel angebunden. Baseline-Aufzeichnung ohne Effekt. Kein Eingriff in DeckBild, SteamOS oder Startoptionen.</div></PanelSectionRow>
    </PanelSection>
  </>;
}
export default definePlugin(()=>({name:"DeckBild Lab",titleView:<div className={staticClasses.Title}>DeckBild Lab</div>,content:<Content/>,icon:<FaFlask/>}));
