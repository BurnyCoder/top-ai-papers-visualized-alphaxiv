"""Exercise actual OPFS, range fallback, checksums and paid-call ordering without a provider."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from threading import Thread

from playwright.sync_api import sync_playwright
import pytest

from atlas.io import ROOT


@pytest.fixture
def client():
    handler = partial(SimpleHTTPRequestHandler, directory=ROOT/"src"/"atlas"/"full_web")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        channel = os.getenv("ATLAS_BROWSER_CHANNEL", "msedge" if os.name == "nt" else "chromium")
        browser = pw.chromium.launch(channel=channel)
        try:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{server.server_port}/ranking.js")
            page.route("**/semantic-providers.js", lambda route: route.fulfill(
                content_type="text/javascript", body="""
                export async function embed({explicit}) {
                  if (!explicit) throw Error("not authorized");
                  window.requests++;
                  const query=new Float32Array(3072); query[0]=1; return query;
                }"""))
            page.evaluate(r"""async ()=>{
              const {SemanticClient}=await import("./semantic-client.js");
              const {sha256}=await import("./data.js");
              window.requests=0; window.transfers=[]; window.damage=true; window.range=false;
              const n=3,dim=3072,order="a".repeat(64),snapshot="2026-11-30-all";
              const info={count:n,snapshot,ordered_group_sha256:order};
              const manifest={...info,upper:{sha256:order},lower:{sha256:order}};
              const tree={n,manifest,lowerPairs:new Uint32Array([0,1]),upper:new Uint32Array([3,2]),
                          async ensureLower(){window.lower=true;}};
              const data=new Float32Array(dim*n); data[0]=data[dim+1]=1; data[dim*2]=-1;
              const norms=new Float32Array([Math.SQRT2,1]);
              const url="vectors.npy",offset=128;
              const hashes=await Promise.all([0,1,2].map(i=>sha256(data.subarray(i*dim,(i+1)*dim))));
              const full={m:0,step:1,parts:[{url,offset,start:0,end:n,hashes}],
                          norms:{url:"lengths.bin",bytes:norms.byteLength,sha256:await sha256(norms)}};
              window.index={version:1,...info,upper:order,lower:order,
                  models:{openai:{repo:"text-embedding-3-large",revision:"original",dim,full}}};
              window.make=()=>new SemanticClient({tree,edition:{snapshot,semantic:"semantic.json"},catalog:{info}});
              window.client=make();
              window.args={model:"openai",precision:"full",query:"idea",mask:Uint8Array.of(1,1,1),
                           paperLimit:3,clusterLimit:2,cut:2,explicit:true};
              window.local=new File([new Uint8Array(offset),data], "embeddings.npy");
              window.fetch=async (target,options={})=>{
                const name=new URL(target,location.href).pathname.split("/").pop();
                if(name==="semantic.json")return Response.json(index);
                transfers.push(name);
                if(name==="lengths.bin")return new Response(norms);
                if(name!==url)throw Error(name);
                const copy=data.slice();
                if(damage)copy[dim+1]=3;
                const file=new Blob([new Uint8Array(offset),copy]);
                const start=Number(new Headers(options.headers).get("range")?.match(/bytes=(\d+)/)?.[1]);
                if(range&&start>0)return new Response(file.slice(start),{status:206,
                    headers:{"Content-Range":"bytes "+start+"-"+(file.size-1)+"/"+file.size}});
                return new Response(file);
              };
            }""")
            yield page
        finally:
            browser.close()
            server.shutdown()


@pytest.mark.parametrize("use_range", [True, False])
def test_resume_before_billing(client, use_range):
    page = client
    assert page.evaluate("async()=> (await client.info(args)).cached") == 0
    assert page.evaluate("transfers") == []
    assert "checksum" in page.evaluate("async()=>client.search(args).catch(e=>e.message)").lower()
    assert page.evaluate("requests") == 0
    assert page.evaluate("async()=> (await client.info(args)).cached") == 8+3072*4
    page.evaluate("flag=>{damage=false;window.range=flag;}", use_range)
    assert page.evaluate("async()=> (await client.search(args)).papers.map(p=>p.id)") == [0, 1, 2]
    assert page.evaluate("requests") == 1
    assert page.evaluate("transfers") == ["lengths.bin", "vectors.npy", "vectors.npy"]
    page.evaluate("async()=>{client.clear();window.client=make();await client.prepare(args)}")
    assert page.evaluate("transfers.length") == 3
    assert page.evaluate("async()=>{await client.remove(args); return (await client.info(args)).cached}") == 0


def test_select_original_without_copying(client):
    client.evaluate("async()=>client.prepare({...args,files:[local]})")
    assert client.evaluate("async()=> (await client.search(args)).papers[0].id") == 0
    assert client.evaluate("transfers") == ["lengths.bin"]


@pytest.mark.parametrize("change", ["index.upper='b'.repeat(64)", "index.count++",
                                    "index.models.openai.repo='wrong'", "index.models.openai.full.parts[0].end=2"])
def test_mixed_release_never_reaches_provider(client, change):
    client.evaluate(change)
    assert client.evaluate("async()=>client.search(args).then(()=>false,()=>true)")
    assert client.evaluate("requests") == 0
    assert client.evaluate("transfers") == []
