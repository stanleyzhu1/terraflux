//! SQLite-backed repository. One struct, one concrete implementation — no
//! trait abstraction yet (per MVP scope). The method surface is what the
//! GraphQL resolvers consume, mirroring the spec's query shape.

use anyhow::Result;
use chrono::NaiveDate;
use sqlx::sqlite::{SqliteConnectOptions, SqlitePoolOptions};
use sqlx::SqlitePool;
use std::str::FromStr;

use crate::domain::{BilateralPartner, Entity, Flow, Observation};

#[derive(Clone)]
pub struct SqliteRepo {
    pool: SqlitePool,
}

impl SqliteRepo {
    pub async fn connect(url: &str) -> Result<Self> {
        // Accept either "sqlite://path" or "sqlite:path" or a raw path.
        let opts = SqliteConnectOptions::from_str(url)?.create_if_missing(false);
        let pool = SqlitePoolOptions::new()
            .max_connections(8)
            .connect_with(opts)
            .await?;
        Ok(Self { pool })
    }

    pub fn pool(&self) -> &SqlitePool {
        &self.pool
    }

    // ---- entities -------------------------------------------------------

    pub async fn entity(&self, entity_id: &str) -> Result<Option<Entity>> {
        let row = sqlx::query_as::<_, (String, String, String, Option<f64>, Option<f64>)>(
            "SELECT entity_id, type, display_name, lat, lon FROM entities WHERE entity_id = ?",
        )
        .bind(entity_id)
        .fetch_optional(&self.pool)
        .await?;
        Ok(row.map(|(id, t, name, lat, lon)| Entity {
            entity_id: id,
            r#type: t,
            display_name: name,
            lat,
            lon,
        }))
    }

    pub async fn all_countries(&self) -> Result<Vec<Entity>> {
        let rows = sqlx::query_as::<_, (String, String, String, Option<f64>, Option<f64>)>(
            "SELECT entity_id, type, display_name, lat, lon FROM entities \
             WHERE type = 'country' ORDER BY entity_id",
        )
        .fetch_all(&self.pool)
        .await?;
        Ok(rows
            .into_iter()
            .map(|(id, t, name, lat, lon)| Entity {
                entity_id: id,
                r#type: t,
                display_name: name,
                lat,
                lon,
            })
            .collect())
    }

    // ---- observations ---------------------------------------------------

    pub async fn observations_for_date(
        &self,
        commodity_id: &str,
        metric: &str,
        ts: NaiveDate,
    ) -> Result<Vec<Observation>> {
        let rows = sqlx::query_as::<_, (NaiveDate, String, String, String, f64, String, String)>(
            "SELECT ts, entity_id, commodity_id, metric, value, unit, source_id \
             FROM observations WHERE commodity_id = ? AND metric = ? AND ts = ?",
        )
        .bind(commodity_id)
        .bind(metric)
        .bind(ts)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter().map(|r| Observation {
            ts: r.0, entity_id: r.1, commodity_id: r.2, metric: r.3,
            value: r.4, unit: r.5, source_id: r.6,
        }).collect())
    }

    pub async fn all_observations(
        &self,
        commodity_id: &str,
        metric: &str,
    ) -> Result<Vec<Observation>> {
        let rows = sqlx::query_as::<_, (NaiveDate, String, String, String, f64, String, String)>(
            "SELECT ts, entity_id, commodity_id, metric, value, unit, source_id \
             FROM observations WHERE commodity_id = ? AND metric = ? ORDER BY ts, entity_id",
        )
        .bind(commodity_id)
        .bind(metric)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter().map(|r| Observation {
            ts: r.0, entity_id: r.1, commodity_id: r.2, metric: r.3,
            value: r.4, unit: r.5, source_id: r.6,
        }).collect())
    }

    pub async fn all_flows(&self, commodity_id: &str) -> Result<Vec<Flow>> {
        let rows = sqlx::query_as::<_, (NaiveDate, NaiveDate, String, String, String, f64, String, String)>(
            "SELECT period_start, period_end, source_entity, dest_entity, \
                    commodity_id, volume, unit, source_id \
             FROM flows WHERE commodity_id = ? ORDER BY period_start, source_entity, dest_entity",
        )
        .bind(commodity_id)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter().map(|r| Flow {
            period_start: r.0, period_end: r.1,
            source_entity: r.2, dest_entity: r.3,
            commodity_id: r.4, volume: r.5, unit: r.6, source_id: r.7,
        }).collect())
    }

    pub async fn observations_for_entity(
        &self,
        entity_id: &str,
        commodity_id: &str,
        metric: &str,
    ) -> Result<Vec<Observation>> {
        let rows = sqlx::query_as::<_, (NaiveDate, String, String, String, f64, String, String)>(
            "SELECT ts, entity_id, commodity_id, metric, value, unit, source_id \
             FROM observations \
             WHERE entity_id = ? AND commodity_id = ? AND metric = ? \
             ORDER BY ts",
        )
        .bind(entity_id)
        .bind(commodity_id)
        .bind(metric)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter().map(|r| Observation {
            ts: r.0, entity_id: r.1, commodity_id: r.2, metric: r.3,
            value: r.4, unit: r.5, source_id: r.6,
        }).collect())
    }

    pub async fn price_on(
        &self,
        commodity_id: &str,
        ts: NaiveDate,
    ) -> Result<Option<f64>> {
        let row = sqlx::query_as::<_, (f64,)>(
            "SELECT value FROM observations \
             WHERE commodity_id = ? AND metric = 'price_brent' AND ts = ? AND entity_id = 'WORLD'",
        )
        .bind(commodity_id)
        .bind(ts)
        .fetch_optional(&self.pool)
        .await?;
        Ok(row.map(|r| r.0))
    }

    pub async fn production_for(
        &self,
        entity_id: &str,
        commodity_id: &str,
        ts: NaiveDate,
    ) -> Result<Option<f64>> {
        let row = sqlx::query_as::<_, (f64,)>(
            "SELECT value FROM observations \
             WHERE entity_id = ? AND commodity_id = ? AND metric = 'production_kbd' AND ts = ?",
        )
        .bind(entity_id)
        .bind(commodity_id)
        .bind(ts)
        .fetch_optional(&self.pool)
        .await?;
        Ok(row.map(|r| r.0))
    }

    // ---- flows ----------------------------------------------------------

    pub async fn flows_for_period(
        &self,
        commodity_id: &str,
        period_start: NaiveDate,
    ) -> Result<Vec<Flow>> {
        let rows = sqlx::query_as::<_, (NaiveDate, NaiveDate, String, String, String, f64, String, String)>(
            "SELECT period_start, period_end, source_entity, dest_entity, \
                    commodity_id, volume, unit, source_id \
             FROM flows WHERE commodity_id = ? AND period_start = ?",
        )
        .bind(commodity_id)
        .bind(period_start)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter().map(|r| Flow {
            period_start: r.0, period_end: r.1,
            source_entity: r.2, dest_entity: r.3,
            commodity_id: r.4, volume: r.5, unit: r.6, source_id: r.7,
        }).collect())
    }

    pub async fn top_partners_inbound(
        &self,
        commodity_id: &str,
        entity_id: &str,
        period_start: NaiveDate,
        limit: i64,
    ) -> Result<Vec<BilateralPartner>> {
        let rows = sqlx::query_as::<_, (String, f64)>(
            "SELECT source_entity, volume FROM flows \
             WHERE commodity_id = ? AND dest_entity = ? AND period_start = ? \
             ORDER BY volume DESC LIMIT ?",
        )
        .bind(commodity_id)
        .bind(entity_id)
        .bind(period_start)
        .bind(limit)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter()
            .map(|(e, v)| BilateralPartner { entity_id: e, volume: v })
            .collect())
    }

    pub async fn top_partners_outbound(
        &self,
        commodity_id: &str,
        entity_id: &str,
        period_start: NaiveDate,
        limit: i64,
    ) -> Result<Vec<BilateralPartner>> {
        let rows = sqlx::query_as::<_, (String, f64)>(
            "SELECT dest_entity, volume FROM flows \
             WHERE commodity_id = ? AND source_entity = ? AND period_start = ? \
             ORDER BY volume DESC LIMIT ?",
        )
        .bind(commodity_id)
        .bind(entity_id)
        .bind(period_start)
        .bind(limit)
        .fetch_all(&self.pool)
        .await?;
        Ok(rows.into_iter()
            .map(|(e, v)| BilateralPartner { entity_id: e, volume: v })
            .collect())
    }

    pub async fn totals_bilateral(
        &self,
        commodity_id: &str,
        entity_id: &str,
        period_start: NaiveDate,
    ) -> Result<(f64, f64)> {
        // CAST to REAL: SQLite returns INTEGER affinity when SUM is NULL and
        // COALESCE fills with the literal 0.
        let row = sqlx::query_as::<_, (f64, f64)>(
            "SELECT \
               CAST(COALESCE((SELECT SUM(volume) FROM flows \
                  WHERE commodity_id = ?1 AND source_entity = ?2 AND period_start = ?3), 0) AS REAL), \
               CAST(COALESCE((SELECT SUM(volume) FROM flows \
                  WHERE commodity_id = ?1 AND dest_entity = ?2 AND period_start = ?3), 0) AS REAL)",
        )
        .bind(commodity_id)
        .bind(entity_id)
        .bind(period_start)
        .fetch_one(&self.pool)
        .await?;
        Ok((row.0, row.1))
    }

    pub async fn month_bounds(&self, commodity_id: &str) -> Result<Option<(NaiveDate, NaiveDate)>> {
        let row = sqlx::query_as::<_, (Option<NaiveDate>, Option<NaiveDate>)>(
            "SELECT MIN(ts), MAX(ts) FROM observations \
             WHERE commodity_id = ? AND metric = 'price_brent'",
        )
        .bind(commodity_id)
        .fetch_one(&self.pool)
        .await?;
        Ok(match (row.0, row.1) {
            (Some(a), Some(b)) => Some((a, b)),
            _ => None,
        })
    }
}
