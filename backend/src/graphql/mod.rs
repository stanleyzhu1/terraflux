//! GraphQL schema. Mirrors the sketch in system-design §5.

use async_graphql::{Context, EmptyMutation, EmptySubscription, Object, Schema, SimpleObject, ID};
use chrono::NaiveDate;

use crate::domain::{layers_registry, CountryDetail, Entity, Flow, Observation};
use crate::repository::SqliteRepo;

pub type ApiSchema = Schema<QueryRoot, EmptyMutation, EmptySubscription>;

pub fn build_schema(repo: SqliteRepo) -> ApiSchema {
    Schema::build(QueryRoot, EmptyMutation, EmptySubscription)
        .data(repo)
        .finish()
}

// ---- output types ---------------------------------------------------------

#[derive(SimpleObject, Clone)]
pub struct LayerGql {
    pub id: ID,
    pub display_name: String,
    pub status: String,
    pub price_label: Option<String>,
    pub description: String,
}

#[derive(SimpleObject, Clone)]
pub struct EntityGql {
    pub entity_id: ID,
    pub display_name: String,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
}

#[derive(SimpleObject, Clone)]
pub struct CountryMetricGql {
    pub entity_id: ID,
    pub metric: String,
    pub value: f64,
    pub unit: String,
}

#[derive(SimpleObject, Clone)]
pub struct FlowGql {
    pub from: ID,
    pub to: ID,
    pub volume: f64,
    pub unit: String,
}

#[derive(SimpleObject, Clone)]
pub struct WorldStateGql {
    pub layer_id: ID,
    pub date: NaiveDate,
    pub country_metrics: Vec<CountryMetricGql>,
    pub flows: Vec<FlowGql>,
    pub price: Option<f64>,
    pub price_label: Option<String>,
}

#[derive(SimpleObject, Clone)]
pub struct BilateralPartnerGql {
    pub entity_id: ID,
    pub volume: f64,
}

#[derive(SimpleObject, Clone)]
pub struct MetricPointGql {
    pub ts: NaiveDate,
    pub value: f64,
}

#[derive(SimpleObject, Clone)]
pub struct CountryDetailGql {
    pub entity: EntityGql,
    pub production: Option<f64>,
    pub imports: Vec<BilateralPartnerGql>,
    pub exports: Vec<BilateralPartnerGql>,
    pub net_export: Option<f64>,
    pub trend: Vec<MetricPointGql>,
}

#[derive(SimpleObject, Clone)]
pub struct TimelineBoundsGql {
    pub layer_id: ID,
    pub start: NaiveDate,
    pub end: NaiveDate,
}

// ---- bulk bundle (matches the frontend's static LayerDataset shape) -------

#[derive(SimpleObject, Clone)]
pub struct CountryMetaGql {
    pub iso3: ID,
    pub name: String,
    pub lat: f64,
    pub lon: f64,
}

#[derive(SimpleObject, Clone)]
pub struct ProductionPointGql {
    pub iso3: ID,
    pub date: String,    // MonthKey "YYYY-MM"
    pub value: f64,
}

#[derive(SimpleObject, Clone)]
pub struct FlowPointGql {
    pub from: ID,
    pub to: ID,
    pub date: String,
    pub value: f64,
}

#[derive(SimpleObject, Clone)]
pub struct PricePointGql {
    pub date: String,
    pub value: f64,
}

#[derive(SimpleObject, Clone)]
pub struct FreshnessGql {
    pub production: String,
    pub trade: String,
    pub price: String,
    pub note: Option<String>,
}

#[derive(SimpleObject, Clone)]
pub struct LayerBundleGql {
    pub commodity_id: ID,
    pub display_name: String,
    pub unit_production: String,
    pub unit_flows: String,
    pub unit_price: String,
    pub price_label: String,
    pub date_start: String,
    pub date_end: String,
    pub freshness: FreshnessGql,
    pub countries: Vec<CountryMetaGql>,
    pub production: Vec<ProductionPointGql>,
    pub flows: Vec<FlowPointGql>,
    pub price: Vec<PricePointGql>,
}

fn month_key(d: NaiveDate) -> String {
    use chrono::Datelike;
    format!("{:04}-{:02}", d.year(), d.month())
}

// ---- conversions ----------------------------------------------------------

impl From<Entity> for EntityGql {
    fn from(e: Entity) -> Self {
        Self {
            entity_id: e.entity_id.into(),
            display_name: e.display_name,
            lat: e.lat,
            lon: e.lon,
        }
    }
}

impl From<Observation> for CountryMetricGql {
    fn from(o: Observation) -> Self {
        Self {
            entity_id: o.entity_id.into(),
            metric: o.metric,
            value: o.value,
            unit: o.unit,
        }
    }
}

impl From<Flow> for FlowGql {
    fn from(f: Flow) -> Self {
        Self {
            from: f.source_entity.into(),
            to: f.dest_entity.into(),
            volume: f.volume,
            unit: f.unit,
        }
    }
}

impl From<CountryDetail> for CountryDetailGql {
    fn from(d: CountryDetail) -> Self {
        Self {
            entity: d.entity.into(),
            production: d.production,
            imports: d.imports.into_iter()
                .map(|p| BilateralPartnerGql { entity_id: p.entity_id.into(), volume: p.volume })
                .collect(),
            exports: d.exports.into_iter()
                .map(|p| BilateralPartnerGql { entity_id: p.entity_id.into(), volume: p.volume })
                .collect(),
            net_export: d.net_export,
            trend: d.trend.into_iter()
                .map(|o| MetricPointGql { ts: o.ts, value: o.value })
                .collect(),
        }
    }
}

// ---- root -----------------------------------------------------------------

pub struct QueryRoot;

#[Object]
impl QueryRoot {
    async fn layers(&self) -> Vec<LayerGql> {
        layers_registry()
            .into_iter()
            .map(|l| LayerGql {
                id: l.id.into(),
                display_name: l.display_name,
                status: l.status,
                price_label: l.price_label,
                description: l.description,
            })
            .collect()
    }

    async fn world_state(
        &self,
        ctx: &Context<'_>,
        layer_id: ID,
        date: NaiveDate,
    ) -> async_graphql::Result<WorldStateGql> {
        let repo = ctx.data::<SqliteRepo>()?;
        let commodity = commodity_for_layer(layer_id.as_str())?;

        let obs = repo.observations_for_date(commodity, "production_kbd", date).await?;
        let flows = repo.flows_for_period(commodity, date).await?;
        let price = repo.price_on(commodity, date).await?;

        let price_label = layers_registry()
            .into_iter()
            .find(|l| l.id == layer_id.as_str())
            .and_then(|l| l.price_label);

        Ok(WorldStateGql {
            layer_id,
            date,
            country_metrics: obs.into_iter().map(Into::into).collect(),
            flows: flows.into_iter().map(Into::into).collect(),
            price,
            price_label,
        })
    }

    async fn country(
        &self,
        ctx: &Context<'_>,
        entity_id: ID,
        layer_id: ID,
        date: NaiveDate,
        #[graphql(default = 5)] top_n: i32,
    ) -> async_graphql::Result<Option<CountryDetailGql>> {
        let repo = ctx.data::<SqliteRepo>()?;
        let commodity = commodity_for_layer(layer_id.as_str())?;
        let Some(entity) = repo.entity(entity_id.as_str()).await? else {
            return Ok(None);
        };
        let (exports_total, imports_total) =
            repo.totals_bilateral(commodity, entity_id.as_str(), date).await?;
        let production = repo.production_for(entity_id.as_str(), commodity, date).await?;
        let imports = repo.top_partners_inbound(commodity, entity_id.as_str(), date, top_n as i64).await?;
        let exports = repo.top_partners_outbound(commodity, entity_id.as_str(), date, top_n as i64).await?;
        let trend = repo.observations_for_entity(entity_id.as_str(), commodity, "production_kbd").await?;

        let net_export = if production.is_some() || exports_total > 0.0 || imports_total > 0.0 {
            Some(exports_total - imports_total)
        } else {
            None
        };

        let detail = CountryDetail {
            entity, production, imports, exports, net_export, trend,
        };
        Ok(Some(detail.into()))
    }

    async fn timeline_bounds(
        &self,
        ctx: &Context<'_>,
        layer_id: ID,
    ) -> async_graphql::Result<Option<TimelineBoundsGql>> {
        let repo = ctx.data::<SqliteRepo>()?;
        let commodity = commodity_for_layer(layer_id.as_str())?;
        Ok(repo.month_bounds(commodity).await?.map(|(start, end)| TimelineBoundsGql {
            layer_id, start, end,
        }))
    }

    /// Bulk dataset for a layer — mirrors the frontend's static JSON shape.
    /// Used to swap the `/data/crude_oil.json` loader over to GraphQL with
    /// minimum client-side churn. Prefer the granular resolvers when you
    /// only need one slice.
    async fn layer_bundle(
        &self,
        ctx: &Context<'_>,
        layer_id: ID,
    ) -> async_graphql::Result<LayerBundleGql> {
        let repo = ctx.data::<SqliteRepo>()?;
        let commodity = commodity_for_layer(layer_id.as_str())?;

        let layer = layers_registry()
            .into_iter()
            .find(|l| l.id == layer_id.as_str())
            .ok_or_else(|| async_graphql::Error::new("unknown layer"))?;

        let countries = repo.all_countries().await?
            .into_iter()
            .filter(|e| e.lat.is_some() && e.lon.is_some())
            .map(|e| CountryMetaGql {
                iso3: e.entity_id.into(),
                name: e.display_name,
                lat: e.lat.unwrap_or(0.0),
                lon: e.lon.unwrap_or(0.0),
            })
            .collect();

        let prod_obs = repo.all_observations(commodity, "production_kbd").await?;
        let production: Vec<ProductionPointGql> = prod_obs
            .into_iter()
            .map(|o| ProductionPointGql {
                iso3: o.entity_id.into(),
                date: month_key(o.ts),
                value: o.value,
            })
            .collect();

        let flow_rows = repo.all_flows(commodity).await?;
        let flows: Vec<FlowPointGql> = flow_rows
            .into_iter()
            .map(|f| FlowPointGql {
                from: f.source_entity.into(),
                to: f.dest_entity.into(),
                date: month_key(f.period_start),
                value: f.volume,
            })
            .collect();

        let price_obs = repo.all_observations(commodity, "price_brent").await?;
        let price: Vec<PricePointGql> = price_obs
            .into_iter()
            .map(|o| PricePointGql { date: month_key(o.ts), value: o.value })
            .collect();

        let (date_start, date_end) = match repo.month_bounds(commodity).await? {
            Some((a, b)) => (month_key(a), month_key(b)),
            None => (String::new(), String::new()),
        };

        Ok(LayerBundleGql {
            commodity_id: commodity.into(),
            display_name: layer.display_name,
            unit_production: "kbd".into(),
            unit_flows: "kbd".into(),
            unit_price: "USD/bbl".into(),
            price_label: layer.price_label.unwrap_or_else(|| "price".into()),
            date_start,
            date_end,
            freshness: FreshnessGql {
                production: "live".into(),
                trade: "synthetic (MVP)".into(),
                price: "live".into(),
                note: Some(
                    "Brent price + country production are live EIA. Bilateral flows \
                     are synthetic until Comtrade Plus is provisioned.".into(),
                ),
            },
            countries,
            production,
            flows,
            price,
        })
    }
}

fn commodity_for_layer(layer_id: &str) -> async_graphql::Result<&'static str> {
    match layer_id {
        "crude_oil" => Ok("crude_oil"),
        _ => Err(async_graphql::Error::new(format!(
            "layer '{layer_id}' is not ready (MVP ships crude_oil only)"
        ))),
    }
}
