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
}

fn commodity_for_layer(layer_id: &str) -> async_graphql::Result<&'static str> {
    match layer_id {
        "crude_oil" => Ok("crude_oil"),
        _ => Err(async_graphql::Error::new(format!(
            "layer '{layer_id}' is not ready (MVP ships crude_oil only)"
        ))),
    }
}
