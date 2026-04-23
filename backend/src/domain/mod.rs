//! Pure domain types. No DB or HTTP dependencies; these are the shapes used
//! by resolvers and repositories.

use chrono::NaiveDate;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Entity {
    pub entity_id: String,
    pub r#type: String,
    pub display_name: String,
    pub lat: Option<f64>,
    pub lon: Option<f64>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Observation {
    pub ts: NaiveDate,
    pub entity_id: String,
    pub commodity_id: String,
    pub metric: String,
    pub value: f64,
    pub unit: String,
    pub source_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Flow {
    pub period_start: NaiveDate,
    pub period_end: NaiveDate,
    pub source_entity: String,
    pub dest_entity: String,
    pub commodity_id: String,
    pub volume: f64,
    pub unit: String,
    pub source_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BilateralPartner {
    pub entity_id: String,
    pub volume: f64,
}

#[derive(Debug, Clone)]
pub struct CountryDetail {
    pub entity: Entity,
    pub production: Option<f64>,
    pub imports: Vec<BilateralPartner>,
    pub exports: Vec<BilateralPartner>,
    pub net_export: Option<f64>,
    pub trend: Vec<Observation>,
}

#[derive(Debug, Clone)]
pub struct WorldState {
    pub date: NaiveDate,
    pub production: Vec<Observation>,
    pub flows: Vec<Flow>,
    pub price: Option<f64>,
}

#[derive(Debug, Clone)]
pub struct Layer {
    pub id: String,
    pub display_name: String,
    pub status: String,
    pub price_label: Option<String>,
    pub description: String,
}

pub fn layers_registry() -> Vec<Layer> {
    vec![
        Layer {
            id: "crude_oil".into(),
            display_name: "Crude Oil".into(),
            status: "ready".into(),
            price_label: Some("Brent".into()),
            description: "Production, bilateral trade, and spot price.".into(),
        },
        Layer {
            id: "electricity".into(),
            display_name: "Electricity".into(),
            status: "coming_soon".into(),
            price_label: None,
            description: "Generation mix and cross-border flows (ENTSO-E / EIA-930).".into(),
        },
        Layer {
            id: "gold".into(),
            display_name: "Gold".into(),
            status: "coming_soon".into(),
            price_label: None,
            description: "Central-bank reserves and LBMA fix price.".into(),
        },
    ]
}
