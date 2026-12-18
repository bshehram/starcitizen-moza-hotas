//! Invented frames for the tests and for `scbridge-mock`: nothing in them comes from a game.

use sc_telemetry_proto::v1::{
    ActorContract, ActorFrame, ActorState, ActorVitals, ContractDetails, FrameHeader, GameFrame,
    TelemetryStreamResponse,
};

/// The revision of the invented tracked contract.
pub const CONTRACT_REVISION: u32 = 3;

/// `count` frames with headers (sequence 1001 on, one apart), a game frame, a heart rate and an
/// invented tracked contract whose details come in the first frame only (as the game sends them
/// once per revision).
pub fn invented_frames(count: usize) -> Vec<TelemetryStreamResponse> {
    (0..count)
        .map(|index| {
            let sequence = 1001 + index as u64;
            TelemetryStreamResponse {
                header: Some(FrameHeader { sequence, game_time_unix_ms: 1_700_000_000_000 + 20 * index as i64 }),
                game: Some(GameFrame { menu_open: false, game_mode: "Invented_Mode".to_owned(), ..Default::default() }),
                actor: Some(ActorFrame {
                    vitals: Some(ActorVitals { heart_rate: 60.0 + index as f32, ..Default::default() }),
                    state: Some(ActorState {
                        tracked_contract: Some(ActorContract {
                            revision: CONTRACT_REVISION,
                            details: (index == 0).then(|| ContractDetails {
                                title: "Invented Contract".to_owned(),
                                objectives_completed: 1,
                                objectives_total: 4,
                                ..Default::default()
                            }),
                        }),
                        ..Default::default()
                    }),
                    ..Default::default()
                }),
                ..Default::default()
            }
        })
        .collect()
}
