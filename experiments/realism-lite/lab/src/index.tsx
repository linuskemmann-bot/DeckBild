import { ButtonItem, PanelSection, PanelSectionRow, ToggleField, staticClasses } from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useState, useEffect } from "react";
import { FaFlask } from "react-icons/fa";

type Session = { app_id: number; duration_s: number; sample_count: number; fps_from_mean: number | null; recent_fps: number | null; p95_ms_upper_bin: number | null; over_50ms: number };
type Status = { recording: boolean; session: Session | null; error: string | null; saved: number; effect: string; upload: string };
const status = callable<[],Status>("status");
const setRecording = callable<[enabled:boolean],Status>("set_recording");
const exportReports = callable<[],string>("export_reports");
function Content() {
  const [s,setS]=useState<Status|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [report,setReport]=useState("");
  useEffect(()=>{
    let mounted=true;
    const refresh=async()=>{try{const next=await status();if(mounted){setS(next);setError("");}}catch{if(mounted)setError("Backend nicht erreichbar");}};
    void refresh();const timer=setInterval(()=>void refresh(),2000);
    return ()=>{mounted=false;clearInterval(timer);};
  },[]);
  const toggle=async(v:boolean)=>{setBusy(true);try{setS(await setRecording(v));}catch{setError("Aufzeichnung konnte nicht geändert werden");}finally{setBusy(false);}};
  const exportNow=async()=>{try{const result=await exportReports();setReport(result);try{await navigator.clipboard.writeText(result);toaster.toast({title:"DeckBild Lab",body:"Bericht kopiert"});}catch{toaster.toast({title:"DeckBild Lab",body:"Bericht lokal verfügbar; Zwischenablage nicht unterstützt"});}}catch{setError("Export fehlgeschlagen");}};
  const t=s?.session;
  return <>
    <PanelSection title="Datensammlung">
      <PanelSectionRow><ToggleField label="Spiele automatisch erfassen" checked={s?.recording??false} disabled={busy||!s} onChange={v=>void toggle(v)}/></PanelSectionRow>
      <PanelSectionRow><div>{error||s?.error||(s?.recording?(t?"Aufzeichnung läuft":"Warte auf fokussiertes Spiel"):"Aus")}</div></PanelSectionRow>
      <PanelSectionRow><div>Steam-App: {t?.app_id??"–"} · {t?.duration_s??0} s<br/>FPS aus Messwerten: {t?.recent_fps??"–"}<br/>P95-Frametime (1-ms-Klasse): {t?.p95_ms_upper_bin??"–"}<br/>Messwerte: {t?.sample_count??0} · über 50 ms: {t?.over_50ms??0}</div></PanelSectionRow>
      <PanelSectionRow><div>Lokale Berichte: {s?.saved??0}. Keine automatische Übertragung.</div></PanelSectionRow>
      <PanelSectionRow><ButtonItem layout="below" onClick={()=>void exportNow()}>Berichte anzeigen / kopieren</ButtonItem></PanelSectionRow>
      {report&&<PanelSectionRow><textarea aria-label="JSON-Bericht" readOnly value={report} style={{width:"100%",height:120}}/></PanelSectionRow>}
    </PanelSection>
    <PanelSection title="Realism – Experimental">
      <PanelSectionRow><div>Bildverarbeitung noch nicht im Spiel angebunden. Baseline-Aufzeichnung ohne Effekt. Kein Eingriff in DeckBild, SteamOS oder Startoptionen.</div></PanelSectionRow>
    </PanelSection>
  </>;
}
export default definePlugin(()=>({name:"DeckBild Lab",titleView:<div className={staticClasses.Title}>DeckBild Lab</div>,content:<Content/>,icon:<FaFlask/>}));
