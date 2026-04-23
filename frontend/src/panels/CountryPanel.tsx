import { useMemo } from 'react';
import { useAppStore } from '../app/store';
import type { LayerDataset } from '../data/types';
import { countryDetail, findCountryName } from '../data/queries';
import { Sparkline } from './Sparkline';

interface Props {
  dataset: LayerDataset;
}

export function CountryPanel({ dataset }: Props) {
  const selected = useAppStore((s) => s.selectedCountry);
  const date = useAppStore((s) => s.date);
  const selectCountry = useAppStore((s) => s.selectCountry);

  const detail = useMemo(() => {
    if (!selected) return null;
    return countryDetail(dataset, date, selected);
  }, [dataset, date, selected]);

  if (!selected || !detail) {
    return (
      <aside className="rightpanel" style={{ gridArea: 'rightpanel' }}>
        <div className="rightpanel__empty">
          Click a country to see its production, top trade partners, and trend.
          <br /><br />
          Drag the timeline scrubber to see how flows change over time.
        </div>
      </aside>
    );
  }

  const name = findCountryName(dataset, selected);
  const role = detail.netExport === null
    ? ''
    : detail.netExport > 50 ? 'Net exporter' : detail.netExport < -50 ? 'Net importer' : 'Balanced';

  const trendValues = detail.trend.map((r) => r.value);

  return (
    <aside className="rightpanel" style={{ gridArea: 'rightpanel' }}>
      <div className="country-panel">
        <div className="country-panel__header">
          <div className="country-panel__name">{name}</div>
          <button
            className="country-panel__close"
            onClick={() => selectCountry(null)}
            aria-label="Close"
          >×</button>
        </div>
        <div className="country-panel__role">
          {role} &middot; {date} &middot; {dataset.display_name}
        </div>

        <section>
          <h3>At a glance</h3>
          {detail.production !== null && (
            <div className="stat-row">
              <span className="stat-row__label">Production</span>
              <span className="stat-row__value">
                {formatKbd(detail.production)}
              </span>
            </div>
          )}
          {detail.netExport !== null && (
            <div className="stat-row">
              <span className="stat-row__label">Net exports</span>
              <span className="stat-row__value">
                {detail.netExport >= 0 ? '+' : ''}{formatKbd(detail.netExport)}
              </span>
            </div>
          )}
        </section>

        {detail.imports.length > 0 && (
          <section>
            <h3>Top import sources</h3>
            {detail.imports.map((p) => (
              <div
                key={p.iso3}
                className="partner-row"
                onClick={() => selectCountry(p.iso3)}
              >
                <span className="partner-row__name">{findCountryName(dataset, p.iso3)}</span>
                <span className="partner-row__volume">{formatKbd(p.volume)}</span>
              </div>
            ))}
          </section>
        )}

        {detail.exports.length > 0 && (
          <section>
            <h3>Top export destinations</h3>
            {detail.exports.map((p) => (
              <div
                key={p.iso3}
                className="partner-row"
                onClick={() => selectCountry(p.iso3)}
              >
                <span className="partner-row__name">{findCountryName(dataset, p.iso3)}</span>
                <span className="partner-row__volume">{formatKbd(p.volume)}</span>
              </div>
            ))}
          </section>
        )}

        {trendValues.length > 0 && (
          <section>
            <h3>Production, 2015–present</h3>
            <Sparkline values={trendValues} />
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
              {dataset.unit_production}
            </div>
          </section>
        )}

        <section>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', lineHeight: 1.5 }}>
            Numbers are synthetic for this MVP. Production is modelled from
            ~2019 baselines with drift and seasonality; flow volumes reflect
            directional realities (e.g. Russia → EU decline post-2022) but
            are not sourced from live EIA/Comtrade.
          </div>
        </section>
      </div>
    </aside>
  );
}

function formatKbd(v: number): string {
  if (Math.abs(v) >= 1000) return `${(v / 1000).toFixed(2)} mb/d`;
  return `${v.toFixed(0)} kb/d`;
}
