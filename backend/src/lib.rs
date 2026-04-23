//! terraflux-api library crate — exposes the GraphQL schema + repository so
//! both the binary and integration tests can build it the same way.

pub mod config;
pub mod domain;
pub mod graphql;
pub mod repository;
