"""Write a self-contained analytical canvas using measured benchmark results."""

import json
from pathlib import Path

report = json.loads(Path("runtime/song-benchmark/report.json").read_text())
data = json.dumps(report, ensure_ascii=True)
source = """import {Stack,Row,H1,H2,Text,Stat,Callout,Table,Link,BarChart,TextInput,Button,useState} from "cursor/canvas";
const report = __DATA__;
export default function SongBenchmark(){
 const [query,setQuery]=useState("");
 const [byLoss,setByLoss]=useState(false);
 const s=report.summary;
 const rows=report.songs.filter(r=>(r.artist+" "+r.song).toLowerCase().includes(query.toLowerCase()));
 if(byLoss)rows.sort((a,b)=>b.discarded_fraction-a.discarded_fraction);
 const top=[...report.songs].sort((a,b)=>b.discarded_fraction-a.discarded_fraction).slice(0,8);
 return <Stack gap={20} style={{padding:24,maxWidth:1200,margin:"0 auto"}}>
 <H1>RiffForge · Your 33-song recording test</H1>
 <Text tone="secondary">13 October 2026 · Original-artist Apple recording previews · approximately 15 seconds per track · local API and real background worker</Text>
 <Callout tone="warning" title="The pipeline works; guitar accuracy remains unmeasured.">Every clip completed, but the single-line tab excluded 52% of raw model events. These are full mixes: the system cannot identify which notes belong to guitar. No timestamped guitar reference exists for these preview segments, so no accuracy percentage or F1 is reported.</Callout>
 <Row gap={36} wrap><Stat value={`${s.tested_clips}/${s.songs_requested}`} label="Clips processed successfully"/><Stat value={`${(100*s.discarded_fraction).toFixed(1)}%`} label="Detected events excluded from tab" tone="warning"/><Stat value={`${s.median_end_to_end_seconds.toFixed(3)}s`} label="Median upload-to-result time"/></Row>
 <H2>Where the single-line output loses the most detected material</H2>
 <Text size="small" tone="secondary">Horizontal axis: excluded detected events (%). Vertical axis: song / artist. Lower exclusion is not evidence of better note accuracy.</Text>
 <BarChart categories={top.map(r=>r.song+" / "+r.artist)} series={[{name:"Excluded raw model events",data:top.map(r=>Math.round(r.discarded_fraction*1000)/10),tone:"warning"}]} horizontal height={360} yMax={100} valueSuffix="%" showValues/>
 <Text size="small" tone="tertiary">Source: actual RiffForge API jobs, 13 October 2026. Exclusion = 1 − playable tab events / raw model events. Top eight of 33 recordings, sorted by this structural loss measure.</Text>
 <H2>Recordings and results</H2>
 <Row gap={12} wrap><TextInput type="search" value={query} onChange={setQuery} placeholder="Filter by artist or song" style={{minWidth:260}}/><Button variant="secondary" onClick={()=>setByLoss(!byLoss)}>{byLoss?"Sort by folder order":"Sort by excluded notes"}</Button></Row>
 <Table headers={["Recording link","Version / album","Raw → tab notes","Excluded","Model time (s)","Upload → result (s)"]} rows={rows.map(r=>[<Link key={r.track_id} href={r.source_url}>{r.artist+" — "+r.song}</Link>,r.recording_title+" / "+r.album,`${r.raw_notes} → ${r.tab_notes}`,`${(r.discarded_fraction*100).toFixed(1)}%`,r.model_seconds.toFixed(3),r.end_to_end_seconds.toFixed(3)])} stickyHeader striped/>
 <H2>How to interpret this test</H2>
 <Text>All 1,314 retained notes have valid standard-tuning string/fret mappings; that establishes internal consistency, not musical correctness. The model detected 2,736 events before monophonic selection. Retained events could come from vocals, bass or keyboards as well as guitar.</Text>
 <Text>Preview positions within the full songs are unknown. These clips are not necessarily the intro riffs in your lessons. Peter Gunn uses Duane Eddy's guitar recording; remastered or compilation releases are identified in the version column. Files in your folder supplied song identities and lesson links, not timestamped note labels.</Text>
 <Text>Median model time: {s.median_model_seconds.toFixed(3)}s. Observed batch p95 model time: {s.observed_p95_model_seconds.toFixed(3)}s. Observed batch p95 upload-to-result time: {s.observed_p95_end_to_end_seconds.toFixed(3)}s. This sequential, mostly warm local run is not a production latency guarantee.</Text>
 <Callout tone="info" title="Next useful evaluation">Collect isolated guitar recordings of exact song sections, confirm tuning and label note onsets/pitches. Then measure guitar-note F1 and manual edit rate. Add source separation before expecting faithful tabs from full-band recordings.</Callout>
 <Text size="small" tone="tertiary">Audio and song note sequences remain in the ignored local runtime directory. This report embeds only recording metadata, source links and aggregate measurements.</Text>
 </Stack>;
}
""".replace("__DATA__", data)
Path("runtime/song-benchmark/song-performance.canvas.tsx").write_text(
    source, encoding="utf-8"
)
