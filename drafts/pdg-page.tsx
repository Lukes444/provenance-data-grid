/**
 * DRAFT — Provenance Data Grid page for neprovenance.com
 *
 * Route: /data-grid (or /provenance-data-grid)
 * Place in: /main/nep-app/src/app/(marketing)/data-grid/page.tsx
 *
 * Follows the exact same design patterns as /partnerships and /intelligence.
 * Ready to drop into the NEP app when we're live.
 *
 * NOTE: This is a draft stored in the fleet repo. When ready to deploy:
 * 1. Copy to nep-app/(marketing)/data-grid/page.tsx
 * 2. Add "Data Grid" to Navigation.tsx under Solutions or as a top-level link
 * 3. Add to Footer.tsx links
 * 4. Update the live status URL to point to the production API
 */

import type { Metadata } from 'next';
import Link from 'next/link';
import { ScrollReveal, StaggerChildren, StaggerItem } from '@/components/ui/ScrollReveal';
import { CtaCard } from '@/components/marketing/CtaCard';

export const metadata: Metadata = {
  title: 'Provenance Data Grid — Verified Data Feeds for AI Agents',
  description: 'Multi-source verified data endpoints for AI agents. 28 endpoints, 9.89M healthcare providers, OFAC sanctions screening, SEC financials, business entity verification, and real-time market data. Ed25519 cryptographic attestation. Pay per call via x402.',
  alternates: { canonical: 'https://neprovenance.com/data-grid' },
  openGraph: {
    title: 'Provenance Data Grid — NE Provenance',
    description: 'Verified data feeds for AI agents. Multi-source consensus, cryptographic attestation, 28 endpoints.',
    url: 'https://neprovenance.com/data-grid',
    images: [{ url: '/logos/NEP-og-image.png', width: 1200, height: 630 }],
  },
};

const coverageStats = [
  { label: 'Healthcare Providers', value: '9.89M', sub: 'CMS NPPES, all 50 US states' },
  { label: 'Sanctions Entries', value: '19,596', sub: 'OFAC SDN, exact + fuzzy matching' },
  { label: 'Business Entities', value: '12.4M+', sub: '5 state SOS databases' },
  { label: 'SEC Companies', value: '7,993', sub: 'EDGAR filings + XBRL financials' },
];

const trustFeatures = [
  {
    title: 'Cryptographic Attestation',
    description: 'Every entity intelligence and verified price response is signed with an Ed25519 key. Agents verify signatures against our published public key — proving the data came from us and was not altered in transit.',
    icon: 'M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z',
  },
  {
    title: 'Multi-Source Verification',
    description: 'Price data is queried from three independent, regulated sources — CoinGecko, Coinbase, and Kraken — in parallel. A verified price is returned only when all three agree within 0.5%. Each source value and deviation is included in the response.',
    icon: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4',
  },
  {
    title: 'Confidence Scoring',
    description: 'Entity intelligence reports include a 0.0–1.0 confidence score computed from source authority, cross-source coverage, and data freshness. An entity found in 4 of 5 authoritative sources scores higher than one found in 1 of 5.',
    icon: 'M13 10V3L4 14h7v7l9-11h-7z',
  },
  {
    title: 'Sanctions Screening',
    description: 'Every entity intelligence report includes OFAC SDN screening with exact and fuzzy matching. 19,596 sanctioned entities checked automatically. Results include match type, similarity score, and program details.',
    icon: 'M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z',
  },
  {
    title: 'Graceful Degradation',
    description: 'Three-tier availability: fresh cache, stale cache with age disclosure, and clear error. If an upstream source goes down, the last known good response is served with a staleness flag — not a 502. Upstream health is tracked per source and reported at /health.',
    icon: 'M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z',
  },
  {
    title: 'Rate Limiting',
    description: '60 requests per minute per IP per endpoint. Prevents abuse while allowing high-throughput agent workflows. Rate limit status returned in response headers.',
    icon: 'M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z',
  },
];

const endpointCategories = [
  {
    category: 'Entity Intelligence',
    premium: true,
    endpoints: [
      { path: '/intelligence/entity', price: '$0.025', desc: 'Cross-reference 6+ sources with confidence scoring and attestation' },
    ],
  },
  {
    category: 'Verified Prices',
    premium: true,
    endpoints: [
      { path: '/price/verified/crypto/{symbol}', price: '$0.010', desc: '3-source consensus (CoinGecko, Coinbase, Kraken) with attestation' },
    ],
  },
  {
    category: 'Entity & Compliance',
    endpoints: [
      { path: '/entity/search', price: '$0.005', desc: 'Multi-source: SEC + NPPES + 5 state SOS databases' },
      { path: '/sanctions/screen', price: '$0.005', desc: 'OFAC SDN exact + fuzzy matching (19,596 entries)' },
      { path: '/provider/search', price: '$0.005', desc: '9.89M US healthcare providers by name, NPI, location, specialty' },
      { path: '/provider/at-address', price: '$0.005', desc: 'All providers registered at a specific address' },
      { path: '/company/{cik}', price: '$0.005', desc: 'SEC company detail: tickers, SIC, addresses, recent filings' },
      { path: '/company/{cik}/financials', price: '$0.008', desc: 'Pre-parsed XBRL: revenue, net income, assets, equity, EPS' },
      { path: '/address/enrich', price: '$0.008', desc: 'Cross-source: property + providers + businesses + SEC' },
    ],
  },
  {
    category: 'Market Data',
    endpoints: [
      { path: '/price/crypto/{symbol}', price: '$0.002', desc: 'Price, 24h change, volume, market cap' },
      { path: '/price/crypto', price: '$0.002', desc: 'Top cryptocurrencies ranked by market cap' },
      { path: '/price/stock/{ticker}', price: '$0.003', desc: 'Quote, day range, volume, previous close' },
      { path: '/weather/{coordinates}', price: '$0.002', desc: 'Current conditions + 48h forecast worldwide' },
      { path: '/weather-us/{coordinates}', price: '$0.002', desc: 'NWS current obs + 7-day forecast (US only)' },
      { path: '/news/search', price: '$0.003', desc: 'News headlines by keyword' },
      { path: '/news/headlines', price: '$0.003', desc: 'Top headlines by topic' },
    ],
  },
  {
    category: 'Blockchain',
    endpoints: [
      { path: '/chain/balance/{address}', price: '$0.002', desc: 'Native + ERC-20 balances (Base, Ethereum, Arbitrum)' },
      { path: '/chain/gas', price: '$0.001', desc: 'Gas price + base fee' },
      { path: '/chain/tx/{hash}', price: '$0.003', desc: 'Transaction details + receipt + status' },
    ],
  },
  {
    category: 'Prediction Markets',
    endpoints: [
      { path: '/market/search', price: '$0.003', desc: 'Search Polymarket + Kalshi markets' },
      { path: '/market/quote/{id}', price: '$0.002', desc: 'Current prices, volume, liquidity' },
    ],
  },
  {
    category: 'Web',
    endpoints: [
      { path: '/web/extract', price: '$0.002', desc: 'URL to clean LLM-ready markdown' },
      { path: '/web/search', price: '$0.005', desc: 'Structured web search results' },
    ],
  },
];

export default function ProvenanceDataGridPage() {
  return (
    <div className="bg-white">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify({ '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [{ '@type': 'ListItem', position: 1, name: 'Home', item: 'https://neprovenance.com/' }, { '@type': 'ListItem', position: 2, name: 'Provenance Data Grid' }] }) }} />

      {/* Hero */}
      <section className="py-[55px] lg:py-[89px] bg-gradient-to-br from-navy via-navy-90 to-navy">
        <div className="max-w-7xl mx-auto px-[21px]">
          <div className="max-w-3xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-terracotta mb-[8px] font-heading">
              Provenance Data Grid
            </p>
            <h1 className="font-heading text-[1.65rem] md:text-3xl lg:text-[2.5rem] font-bold text-white leading-[1.15] mb-[21px]">
              Verified data feeds{' '}
              <span className="text-terracotta-50">for AI agents</span>
            </h1>
            <p className="text-[15px] text-white/70 leading-relaxed mb-[8px]">
              28 endpoints serving entity intelligence, sanctions screening, healthcare provider data,
              SEC filings, market prices, weather, and news. Every response from a source we control
              is cryptographically signed. Multi-source price data is verified across three
              independent, regulated sources before attestation.
            </p>
            <p className="text-[15px] text-white/70 leading-relaxed mb-[21px]">
              Built on the same provenance-first principles as our property intelligence platform.
              Agents pay per call via x402 (USDC on Base). No API keys, no accounts, no subscriptions.
            </p>
            <div className="flex flex-wrap gap-3">
              <a href="/docs" className="no-underline inline-flex items-center gap-2 px-5 py-2.5 text-[12px] font-bold text-white rounded-lg uppercase tracking-wide hover:-translate-y-0.5 active:translate-y-0 transition-all group" style={{ background: 'linear-gradient(180deg, #a8432c 0%, #8a3220 100%)', boxShadow: '0 2px 8px rgba(155,48,36,0.25), 0 1px 2px rgba(0,0,0,0.08), inset 0 1px 0 rgba(255,255,255,0.15)', border: '1px solid rgba(120,40,25,0.3)' }}>
                API Documentation
                <svg className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
              </a>
              <a href="/signing/public-key" className="no-underline inline-flex items-center gap-2 px-5 py-2.5 text-[12px] font-bold rounded-lg uppercase tracking-wide hover:-translate-y-0.5 active:translate-y-0 transition-all group" style={{ color: '#ffffff', background: 'rgba(255,255,255,0.08)', border: '1px solid rgba(255,255,255,0.15)' }}>
                Verification Key
                <svg className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* Live status bar */}
      <section className="py-[13px] bg-warm-gray" style={{ borderBottom: '1px solid #e8e8e4' }}>
        <div className="max-w-7xl mx-auto px-[21px]">
          <div className="flex items-center gap-[21px] text-[13px]">
            <div className="flex items-center gap-[8px]">
              <span className="w-[8px] h-[8px] rounded-full bg-success flex-shrink-0" id="pdg-status-dot" />
              <span className="font-semibold text-navy" id="pdg-status-text">Operational</span>
            </div>
            <span className="text-navy-50">Uptime <strong className="text-navy" id="pdg-uptime">--</strong></span>
            <span className="text-navy-50">Calls served <strong className="text-navy" id="pdg-calls">--</strong></span>
          </div>
        </div>
      </section>

      {/* Data coverage */}
      <section className="py-[55px] lg:py-[89px] bg-white">
        <div className="max-w-7xl mx-auto px-[21px]">
          <ScrollReveal>
            <div className="max-w-2xl mb-[34px] lg:mb-[55px]">
              <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-terracotta mb-[8px] font-heading">Data coverage</p>
              <h2 className="font-heading text-2xl md:text-3xl lg:text-[2.25rem] font-bold text-navy mb-[13px] leading-[1.15]">
                Local databases, not proxied APIs
              </h2>
              <p className="text-[15px] leading-relaxed" style={{ color: '#374050' }}>
                Our core datasets are downloaded, verified, and loaded into our own databases.
                When you query healthcare providers, sanctions, or SEC data, the response comes
                from our infrastructure — not a forwarded API call. This means consistent
                sub-100ms response times and zero dependency on upstream availability.
              </p>
            </div>
          </ScrollReveal>

          <StaggerChildren className="grid grid-cols-2 lg:grid-cols-4 gap-[13px] lg:gap-[21px]">
            {coverageStats.map((stat) => (
              <StaggerItem key={stat.label}>
                <div className="rounded-xl p-[21px]" style={{ background: '#f5f5f0', border: '1px solid #e8e8e4' }}>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-navy-50 font-heading mb-[4px]">{stat.label}</p>
                  <p className="font-heading text-[1.75rem] font-bold text-navy leading-none mb-[4px]">{stat.value}</p>
                  <p className="text-[12px] text-navy-60 leading-snug">{stat.sub}</p>
                </div>
              </StaggerItem>
            ))}
          </StaggerChildren>
        </div>
      </section>

      {/* Trust architecture */}
      <section className="py-[55px] lg:py-[89px] bg-warm-gray">
        <div className="max-w-7xl mx-auto px-[21px]">
          <ScrollReveal>
            <div className="max-w-2xl mb-[34px] lg:mb-[55px]">
              <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-terracotta mb-[8px] font-heading">Trust architecture</p>
              <h2 className="font-heading text-2xl md:text-3xl lg:text-[2.25rem] font-bold text-navy mb-[13px] leading-[1.15]">
                Verifiable at every layer
              </h2>
              <p className="text-[15px] leading-relaxed" style={{ color: '#374050' }}>
                The same &ldquo;earn trust with provenance&rdquo; principle that drives our property
                intelligence platform applies to every data feed. Where we control the data, we
                sign it. Where we aggregate external sources, we verify consensus. Where we
                pass through, we say so.
              </p>
            </div>
          </ScrollReveal>

          <StaggerChildren className="grid md:grid-cols-2 lg:grid-cols-3 gap-[13px] lg:gap-[21px]">
            {trustFeatures.map((feature) => (
              <StaggerItem key={feature.title}>
                <div className="rounded-xl p-[21px] lg:p-[34px] h-full bg-white" style={{ border: '1px solid rgba(11,19,68,0.10)', boxShadow: '0 1px 4px rgba(11,19,68,0.06), 0 4px 12px rgba(11,19,68,0.04)' }}>
                  <div className="w-9 h-9 rounded-lg flex items-center justify-center mb-[13px]" style={{ background: '#0b134408' }}>
                    <svg className="w-[18px] h-[18px] text-terracotta" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" viewBox="0 0 24 24">
                      <path d={feature.icon} />
                    </svg>
                  </div>
                  <h3 className="font-heading text-[15px] font-bold text-navy mb-[8px]">{feature.title}</h3>
                  <p className="text-[13px] text-body leading-relaxed">{feature.description}</p>
                </div>
              </StaggerItem>
            ))}
          </StaggerChildren>
        </div>
      </section>

      {/* Endpoints */}
      <section className="py-[55px] lg:py-[89px] bg-white">
        <div className="max-w-7xl mx-auto px-[21px]">
          <ScrollReveal>
            <div className="max-w-2xl mb-[34px] lg:mb-[55px]">
              <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-terracotta mb-[8px] font-heading">Endpoints</p>
              <h2 className="font-heading text-2xl md:text-3xl lg:text-[2.25rem] font-bold text-navy mb-[13px] leading-[1.15]">
                28 endpoints, two pricing tiers
              </h2>
              <p className="text-[15px] leading-relaxed" style={{ color: '#374050' }}>
                Standard endpoints return data from individual sources at $0.001–$0.008 per call.
                Premium endpoints cross-reference multiple sources, verify consensus, and return
                a signed attestation at $0.01–$0.025 per call. Agents pay via x402 — no API key,
                no account, no subscription.
              </p>
            </div>
          </ScrollReveal>

          <div className="space-y-[21px]">
            {endpointCategories.map((cat) => (
              <div key={cat.category}>
                <div className="flex items-center gap-[8px] mb-[8px]">
                  <h3 className="font-heading text-[13px] font-bold text-navy">{cat.category}</h3>
                  {cat.premium && (
                    <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded" style={{ background: '#f5eae9', color: '#9b3024' }}>
                      Premium · Signed
                    </span>
                  )}
                </div>
                <div className="grid md:grid-cols-2 gap-[4px]">
                  {cat.endpoints.map((ep) => (
                    <div key={ep.path} className="flex items-start justify-between gap-3 rounded-lg px-[13px] py-[10px]"
                      style={{
                        background: cat.premium ? '#f5eae9' : '#f5f5f0',
                        borderLeft: cat.premium ? '3px solid #9b3024' : '3px solid transparent',
                      }}>
                      <div className="min-w-0">
                        <code className="text-[12px] font-medium text-navy block truncate">{ep.path}</code>
                        <p className="text-[11px] text-navy-60 mt-[2px] leading-snug">{ep.desc}</p>
                      </div>
                      <span className="text-[11px] font-mono text-navy-50 flex-shrink-0 mt-[2px]">{ep.price}</span>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Infrastructure */}
      <section className="py-[55px] lg:py-[89px] bg-navy text-white">
        <div className="max-w-7xl mx-auto px-[21px]">
          <ScrollReveal>
            <div className="grid lg:grid-cols-5 gap-[34px] lg:gap-[55px] items-start">
              <div className="lg:col-span-3">
                <p className="text-[11px] font-semibold uppercase tracking-[0.15em] text-terracotta mb-[8px] font-heading">Infrastructure</p>
                <h2 className="font-heading text-2xl md:text-3xl lg:text-[2.25rem] font-bold text-white mb-[21px] leading-[1.15]">
                  US-based, always on
                </h2>
                <div className="space-y-[13px] text-[15px] text-white/80 leading-relaxed">
                  <p>
                    Provenance Data Grid runs on dedicated infrastructure in a US datacenter.
                    The same server that hosts our property intelligence platform serves
                    these data feeds — shared infrastructure, shared operational discipline.
                  </p>
                  <p>
                    Settlement is in USDC on Base via the x402 protocol, an open standard
                    stewarded by the Linux Foundation with support from Coinbase, Microsoft,
                    Google, Visa, and Mastercard.
                  </p>
                  <p>
                    Agent discovery happens automatically — the moment a paid call settles,
                    our endpoints appear on Agentic.Market. MCP integration provides native
                    tool access for Claude, ChatGPT, and other AI assistants.
                  </p>
                </div>
              </div>
              <div className="lg:col-span-2">
                <div className="space-y-[8px]">
                  {[
                    { label: 'Entity', value: 'NE Provenance / Intelligent Commitment LLC' },
                    { label: 'Jurisdiction', value: 'Wyoming, United States' },
                    { label: 'Established', value: '2022' },
                    { label: 'Infrastructure', value: 'Dedicated server, US datacenter' },
                    { label: 'Settlement', value: 'USDC on Base (Coinbase L2)' },
                    { label: 'Protocol', value: 'x402 (Linux Foundation)' },
                    { label: 'Signing', value: 'Ed25519' },
                    { label: 'Integration', value: 'x402, MCP, REST/OpenAPI' },
                  ].map((item) => (
                    <div key={item.label} className="flex justify-between items-baseline py-[8px]" style={{ borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
                      <span className="text-[12px] text-white/40">{item.label}</span>
                      <span className="text-[13px] text-white/90 font-medium">{item.value}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </ScrollReveal>
        </div>
      </section>

      {/* CTA */}
      <section className="py-[55px] lg:py-[89px] bg-white">
        <div className="max-w-7xl mx-auto px-[21px]">
          <CtaCard
            eyebrow="Get started"
            title="Start querying in minutes"
            description="No account, no API key, no subscription. Any x402-compatible agent wallet can call our endpoints immediately. Full OpenAPI documentation available."
            primaryHref="/docs"
            primaryText="API Documentation"
            secondaryHref="/contact?interest=data-grid"
            secondaryText="Contact Us"
          />
        </div>
      </section>

      {/* Live status script — update URL to production API when deployed */}
      <script dangerouslySetInnerHTML={{ __html: `
        (function() {
          var API = ''; // Set to production API URL when deployed
          if (!API) return;
          function update() {
            Promise.all([
              fetch(API + '/health').then(function(r){return r.json()}),
              fetch(API + '/metrics').then(function(r){return r.json()})
            ]).then(function(results) {
              var health = results[0], metrics = results[1];
              var dot = document.getElementById('pdg-status-dot');
              var text = document.getElementById('pdg-status-text');
              if (health.status === 'ok') { dot.style.background = '#2d7a4f'; text.textContent = 'All Systems Operational'; }
              else { dot.style.background = '#b45309'; text.textContent = 'Degraded'; }
              var h = Math.floor(metrics.uptime_seconds / 3600);
              var d = Math.floor(h / 24);
              document.getElementById('pdg-uptime').textContent = d > 0 ? d + 'd ' + (h%24) + 'h' : h + 'h';
              document.getElementById('pdg-calls').textContent = metrics.totals.calls.toLocaleString();
            }).catch(function(){});
          }
          update();
          setInterval(update, 30000);
        })();
      `}} />
    </div>
  );
}
