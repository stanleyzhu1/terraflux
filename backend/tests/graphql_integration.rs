//! End-to-end GraphQL integration test.
//!
//! Seeds a temp SQLite DB with a slice of real-shaped data (Brent 2022-03,
//! Saudi production, a handful of flows) and exercises every query the
//! frontend will use.

use async_graphql::{Request, Variables};
use serde_json::{json, Value};
use sqlx::sqlite::SqlitePoolOptions;
use sqlx::Executor;
use std::str::FromStr;

use terraflux_api::graphql::{build_schema, ApiSchema};
use terraflux_api::repository::SqliteRepo;

const SCHEMA_SQL: &str = include_str!("../../ingestion/storage/schema.sql");

async fn seed() -> ApiSchema {
    let tmp = tempfile::NamedTempFile::new().unwrap().into_temp_path();
    let url = format!("sqlite:{}?mode=rwc", tmp.display());
    let opts = sqlx::sqlite::SqliteConnectOptions::from_str(&url)
        .unwrap()
        .create_if_missing(true);
    let pool = SqlitePoolOptions::new().max_connections(1).connect_with(opts).await.unwrap();
    pool.execute(SCHEMA_SQL).await.unwrap();

    // Dimensions.
    sqlx::query("INSERT INTO commodities(commodity_id, display_name, unit_primary) VALUES ('crude_oil','Crude Oil','kbd')")
        .execute(&pool).await.unwrap();
    sqlx::query("INSERT INTO data_sources(source_id, display_name) VALUES ('test','Test')")
        .execute(&pool).await.unwrap();
    let rows: [(&str, &str, Option<f64>, Option<f64>); 5] = [
        ("WORLD", "World", None, None),
        ("RUS", "Russia", Some(61.5), Some(105.3)),
        ("DEU", "Germany", Some(51.2), Some(10.5)),
        ("CHN", "China", Some(35.0), Some(103.8)),
        ("SAU", "Saudi Arabia", Some(23.9), Some(45.1)),
    ];
    for (iso3, name, lat, lon) in rows {
        sqlx::query("INSERT INTO entities(entity_id, type, display_name, lat, lon) VALUES (?, ?, ?, ?, ?)")
            .bind(iso3)
            .bind(if iso3 == "WORLD" { "aggregate" } else { "country" })
            .bind(name)
            .bind(lat)
            .bind(lon)
            .execute(&pool).await.unwrap();
    }

    // Observations: production + price.
    for (ts, entity_id, value) in [
        ("2022-03-01", "SAU", 11500.0f64),
        ("2022-03-01", "RUS", 10800.0),
        ("2023-06-01", "RUS", 10500.0),
    ] {
        sqlx::query("INSERT INTO observations(ts, entity_id, commodity_id, metric, value, unit, source_id) VALUES (?, ?, 'crude_oil','production_kbd',?,'kbd','test')")
            .bind(ts).bind(entity_id).bind(value).execute(&pool).await.unwrap();
    }
    for (ts, value) in [("2022-03-01", 117.25f64), ("2023-06-01", 74.9)] {
        sqlx::query("INSERT INTO observations(ts, entity_id, commodity_id, metric, value, unit, source_id) VALUES (?, 'WORLD','crude_oil','price_brent',?,'USD/bbl','test')")
            .bind(ts).bind(value).execute(&pool).await.unwrap();
    }

    // Flows: Russia→Germany dominant in 2022-03, collapsed in 2023-06; Russia→China rising.
    for (ps, pe, src, dst, vol) in [
        ("2022-03-01", "2022-03-31", "RUS", "DEU", 700.0f64),
        ("2022-03-01", "2022-03-31", "RUS", "CHN", 800.0),
        ("2023-06-01", "2023-06-30", "RUS", "DEU", 35.0),
        ("2023-06-01", "2023-06-30", "RUS", "CHN", 1440.0),
    ] {
        sqlx::query("INSERT INTO flows(period_start, period_end, source_entity, dest_entity, commodity_id, volume, unit, source_id) VALUES (?, ?, ?, ?, 'crude_oil', ?, 'kbd', 'test')")
            .bind(ps).bind(pe).bind(src).bind(dst).bind(vol).execute(&pool).await.unwrap();
    }

    let repo = SqliteRepo::connect(&url).await.unwrap();
    let schema = build_schema(repo);
    std::mem::forget(tmp); // keep the temp file around for the test
    schema
}

#[tokio::test]
async fn layers_exposes_ready_and_coming_soon() {
    let schema = seed().await;
    let resp = schema.execute(Request::new(r#"{ layers { id status } }"#)).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let v: Value = serde_json::from_str(&resp.data.into_json().unwrap().to_string()).unwrap();
    let ids: Vec<&str> = v["layers"].as_array().unwrap().iter()
        .map(|l| l["id"].as_str().unwrap()).collect();
    assert!(ids.contains(&"crude_oil"));
    assert!(ids.contains(&"electricity"));
}

#[tokio::test]
async fn world_state_returns_price_and_flows_for_a_date() {
    let schema = seed().await;
    let query = r#"
      query($date: NaiveDate!) {
        worldState(layerId: "crude_oil", date: $date) {
          date price priceLabel
          countryMetrics { entityId value metric }
          flows { from to volume }
        }
      }"#;
    let vars = Variables::from_json(json!({"date": "2022-03-01"}));
    let resp = schema.execute(Request::new(query).variables(vars)).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let d: Value = resp.data.into_json().unwrap();
    assert!((d["worldState"]["price"].as_f64().unwrap() - 117.25).abs() < 0.01);
    assert_eq!(d["worldState"]["priceLabel"], "Brent");
    let flows = d["worldState"]["flows"].as_array().unwrap();
    assert_eq!(flows.len(), 2);
}

#[tokio::test]
async fn country_returns_ranked_partners_and_net_export() {
    let schema = seed().await;
    let query = r#"
      query($id: ID!, $date: NaiveDate!) {
        country(entityId: $id, layerId: "crude_oil", date: $date, topN: 3) {
          production netExport
          exports { entityId volume }
          imports { entityId volume }
          trend { ts value }
        }
      }"#;
    // Russia in 2023-06 → DEU collapsed, CHN dominant.
    let resp = schema.execute(Request::new(query).variables(
        Variables::from_json(json!({"id": "RUS", "date": "2023-06-01"})),
    )).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let d: Value = resp.data.into_json().unwrap();
    let exports = d["country"]["exports"].as_array().unwrap();
    // Top export should be CHN at 1440.
    assert_eq!(exports[0]["entityId"], "CHN");
    assert!((exports[0]["volume"].as_f64().unwrap() - 1440.0).abs() < 0.01);
    // Net export: 1440 + 35 (exports) - 0 (imports) = 1475.
    assert!((d["country"]["netExport"].as_f64().unwrap() - 1475.0).abs() < 0.01);
    // Trend has rows from both months.
    let trend = d["country"]["trend"].as_array().unwrap();
    assert_eq!(trend.len(), 2);
}

#[tokio::test]
async fn timeline_bounds_exposes_min_and_max() {
    let schema = seed().await;
    let resp = schema.execute(Request::new(r#"{ timelineBounds(layerId: "crude_oil") { start end } }"#)).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let d: Value = resp.data.into_json().unwrap();
    assert_eq!(d["timelineBounds"]["start"], "2022-03-01");
    assert_eq!(d["timelineBounds"]["end"], "2023-06-01");
}

#[tokio::test]
async fn layer_bundle_mirrors_frontend_dataset_shape() {
    let schema = seed().await;
    let query = r#"{
        layerBundle(layerId: "crude_oil") {
          commodityId displayName unitProduction unitFlows unitPrice priceLabel
          dateStart dateEnd
          freshness { production trade price note }
          countries { iso3 name lat lon }
          production { iso3 date value }
          flows { from to date value }
          price { date value }
        }
    }"#;
    let resp = schema.execute(Request::new(query)).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let d: Value = resp.data.into_json().unwrap();
    let b = &d["layerBundle"];
    assert_eq!(b["commodityId"], "crude_oil");
    assert_eq!(b["priceLabel"], "Brent");
    assert_eq!(b["dateStart"], "2022-03");   // MonthKey format
    assert_eq!(b["dateEnd"], "2023-06");

    // Countries excludes WORLD (type='aggregate') and entries missing coords.
    let countries = b["countries"].as_array().unwrap();
    let iso3s: Vec<&str> = countries.iter().map(|c| c["iso3"].as_str().unwrap()).collect();
    assert!(iso3s.contains(&"RUS"));
    assert!(iso3s.contains(&"DEU"));
    assert!(!iso3s.contains(&"WORLD"));

    // Production rows: 2 in 2022-03 (SAU, RUS) + 1 in 2023-06 (RUS).
    assert_eq!(b["production"].as_array().unwrap().len(), 3);
    let prod_sau_mar22 = b["production"].as_array().unwrap().iter()
        .find(|p| p["iso3"] == "SAU" && p["date"] == "2022-03").unwrap();
    assert_eq!(prod_sau_mar22["value"], 11500.0);

    // Flows: 4 synthetic rows seeded. Format "YYYY-MM".
    assert_eq!(b["flows"].as_array().unwrap().len(), 4);
    let first_flow = &b["flows"][0];
    assert!(first_flow["date"].as_str().unwrap().len() == 7, "expected YYYY-MM");

    // Price: 2 monthly points.
    assert_eq!(b["price"].as_array().unwrap().len(), 2);
}

#[tokio::test]
async fn country_returns_null_for_unknown_entity() {
    let schema = seed().await;
    let resp = schema.execute(Request::new(
        r#"{ country(entityId: "XYZ", layerId: "crude_oil", date: "2022-03-01") { production } }"#,
    )).await;
    assert!(resp.errors.is_empty(), "{:?}", resp.errors);
    let d: Value = resp.data.into_json().unwrap();
    assert!(d["country"].is_null());
}
