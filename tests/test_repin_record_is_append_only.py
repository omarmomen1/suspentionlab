"""The re-pin record is append-only.

Every frozen hash in this repository can move, but only with its predecessor and its reason recorded
beside it. That record is what keeps a freeze from being either decorative or a wall: a pin that
cannot be updated for a legitimate documented change gets deleted the first time it is inconvenient,
and then nothing is protected.

This test freezes the record itself. An entry added to either manifest without being added here
fails, an entry removed from either manifest fails, and an entry whose hash was altered fails.
Adding a legitimate re-pin therefore means editing this ledger too, in the same commit, which is the
point - the change is visible in the diff twice.

What it does not prove, and does not claim: where a path was re-pinned twice, the newer cycle's
previous hash cannot be checked against the older cycle's new hash, because the older cycle's new
hash was never recorded anywhere but in the file it pinned.
"""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

MANIFESTS = ("pre_phase4_3_hashes.json", "docs/phase3h1_frozen_phase3h_manifest.json")

RECORD = '{\n    "docs/phase3h1_frozen_phase3h_manifest.json": {\n        "aero_attribution_withdrawal.previous_hashes": {\n            "phase3h_longitudinal_forensic_report.md": "8c4a39eb78525b9c8631a5d4f4831cd487cd076956030d5411a23c4b8441d346",\n            "phase3h_validation_status.md": "0f07a84dade9f4af7889cbc7d3a073493c1e82154ff981bd57b410da392f9f9c"\n        },\n        "maneuver_verdict_basis_recertification.previous_hashes": {\n            "dynamic_lap_sim.py": "0a1968af44a13371c43d92c27995f38be034953e4f74aeaeea93032f79cf54af"\n        },\n        "wave5a2_recertification.previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "4a7e3de081ba0b2212ba97e4259c80772434a72e02b4c7e734668d4c4d90e690"\n        },\n        "wave5a_recertification.previous_hashes": {\n            "magic_formula.py": "31acfd244c5847bd9c7a9b6a8c2ea10cac8aa3da80e5931e39be7bc849f2308e"\n        }\n    },\n    "pre_phase4_3_hashes.json": {\n        "provenance.aero_attribution_withdrawal_previous_hashes": {\n            "docs/phase3h1_frozen_phase3h_manifest.json": "6c5ee1a81e169aa224f4891b755852e14fde98faf32df8115292896c26bf7b01"\n        },\n        "provenance.aero_floor_provenance_previous_hashes": {\n            "src/suspensionlab/physics/suspension_aero_coupling.py": "6000931915bc64d6d97f99c9e5b6c04ba9d7440c6c2f94b614199aa885295d7b"\n        },\n        "provenance.build_stamp_previous_hashes": {\n            "src/suspensionlab/physics/provenance.py": "a38edbe8bca4740b79818fc7f3539bc00ec002f3286ac54714f885aa762e6d3a"\n        },\n        "provenance.bump_profile_frequency_previous_hashes": {\n            "src/suspensionlab/physics/quarter_car.py": "0c02930bc2adbe6456b5a8b067dfc00ede3dcb487d24bc1ca80f29130df9c44a"\n        },\n        "provenance.damper_events_unit_normalisation_previous_hashes": {\n            "src/suspensionlab/physics/telemetry_events.py": "a7888bfe6dadad615d7d6d6f5dc046a6f523c0b0029bfba4dca27267c2cd1b69"\n        },\n        "provenance.damper_unit_normalisation_previous_hashes": {\n            "src/suspensionlab/physics/telemetry_decimation.py": "71a6532bb9ad691a865ff824d4d44ff8f16053d0c2b4b03e237e390d87b00cf3"\n        },\n        "provenance.drive_layout_in_the_manifest_previous_hashes": {\n            "tests/apexsim/golden/engine_defaults.json": "22beb2a79b41fefcd686e346c8306475e8f86b15699245f8297a431022a3e53d"\n        },\n        "provenance.failure_is_not_a_result_previous_hashes": {\n            "src/suspensionlab/physics/ai_engineering_authority.py": "38ae807a0899b594b14cc1cbcc98a1f6c1964fcb0efde32e2b91d17ecada209a",\n            "src/suspensionlab/physics/digital_twin.py": "e7ae267b2c6332033f0b6f0363502fe8cbd8797ef3994e50c1cc292aca969904",\n            "src/suspensionlab/physics/kinematics_sensitivity.py": "21ec2eaa13fbaca1a9336a31e328f0d52f4fc5e1b30ad8ca7232bda626921f12",\n            "src/suspensionlab/physics/parameter_identification.py": "92f1888483c34bebb4df4327cd620aa240bbb3a47db85bceb7b572ecd542e12d"\n        },\n        "provenance.frozen_hash_reconciliation_previous_hashes": {\n            "src/suspensionlab/physics/ai_engineering_authority.py": "15542d11cc35f3fb0e58a0ee6fbaf316613e7674b12b58931b6cba13b5357e4b",\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "7223439f6bae6f119d4d94ba21fc66013430d6fe2894445618c0990ba495f8ff",\n            "src/suspensionlab/physics/full_car.py": "54ee9247823f5e49e61ddcdf63734cdbfa64f638836f3f86727596446bea760d",\n            "src/suspensionlab/physics/half_car.py": "1d46321956a545c690449ecfd9f2ea0c0474ad2c413af19953dea12250a34d98",\n            "src/suspensionlab/physics/handling_model.py": "9c12ebc801d1fbf89e50e35d4ec761257a8938af4adc97ee98b72f43dfc2e27c",\n            "src/suspensionlab/physics/kinematics.py": "73a83e2bdbd315e68862ece77ec92b11936a1f2aff8b672dfc9f34be546606f3",\n            "src/suspensionlab/physics/lap_sim.py": "edff5650a657cf5ea5b01332beff1283a4a6e0bc3388c109bcd6752daaa1101a",\n            "src/suspensionlab/physics/parameter_identification.py": "92f1888483c34bebb4df4327cd620aa240bbb3a47db85bceb7b572ecd542e12d",\n            "src/suspensionlab/physics/pareto_optimizer.py": "620428f09601509cee7c710e8c09cc2ef1be980c074240660d6a7fdae39e090a",\n            "src/suspensionlab/physics/provenance.py": "a38edbe8bca4740b79818fc7f3539bc00ec002f3286ac54714f885aa762e6d3a",\n            "src/suspensionlab/physics/quarter_car.py": "ca776c56d160316cefaeca26dfc63552f3f4fbce576729d31012cbfd1886f021",\n            "src/suspensionlab/physics/track_geometry.py": "e2eb4d372272f3bcd58c794aa1b7e6e48da00f0d8484bb7816c6742af7c70ffe"\n        },\n        "provenance.halfcar_hop_label_previous_hashes": {\n            "src/suspensionlab/physics/half_car.py": "1497f41aa9559f2821c6559211a85bf6aee41350ce3750865e566472f303c96f"\n        },\n        "provenance.handling_display_truthfulness_previous_hashes": {\n            "src/suspensionlab/physics/handling_analysis.py": "bb2ed47844cb50e28caa60a7cde8d8e934c85e19e063cb2786618dd633712f8f"\n        },\n        "provenance.kinematics_none_static_alignment_previous_hashes": {\n            "src/suspensionlab/physics/kinematics.py": "67922fba2e8f430339ebea8b1a7b18eecae4bec3af99273883fa4c6314139a77",\n            "src/suspensionlab/physics/kinematics_facade.py": "0963f0b4adfd0730f5c7daf4d339db0ba07eed6a096f6badbefccb5bfde38656"\n        },\n        "provenance.lapsim_closure_residual_on_the_wire_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "c9680c8c2bf12e8095b43b2063c5fbbd0e63840f9316fa1d3a36c7ea81e3c2f8"\n        },\n        "provenance.lapsim_numbers_say_they_are_not_a_lap_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "12827485450f15c4d3dbe377e6af5a42f533be596f80a5c1d4ea3326e6f33b8a"\n        },\n        "provenance.lapsim_unknown_track_is_an_error_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "c373f2506e5f5664b1a73080989d137c5b07da6ccbb5cfae3129ce884839af36"\n        },\n        "provenance.maneuver_verdict_basis_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "0a1968af44a13371c43d92c27995f38be034953e4f74aeaeea93032f79cf54af"\n        },\n        "provenance.modal_ratio_per_mass_previous_hashes": {\n            "src/suspensionlab/physics/quarter_car.py": "453061700f6298d73da8f978cecfc404c822134f23929645fcf4cfd4aa207d09"\n        },\n        "provenance.number_provenance_bench01_target_previous_hashes": {\n            "src/suspensionlab/physics/capability_contract.py": "d7acd87ee72095f2d45ea20cce4ed771c30ac48453552061875e18d0b040b5f8",\n            "src/suspensionlab/physics/constraint_optimizer.py": "33d8f3d3817c5d8cc65d7c1903756f3777a3f76a5fa21ec0fa1873f81a289867",\n            "src/suspensionlab/physics/digital_twin.py": "5de08be0667908b9c171a3c99a7942e2f478578d66384c8b2e5b7271de1747c3",\n            "src/suspensionlab/physics/kinematics.py": "73a83e2bdbd315e68862ece77ec92b11936a1f2aff8b672dfc9f34be546606f3",\n            "src/suspensionlab/physics/telemetry_parser.py": "8426e1ae653bfb26d9afd40e8064a8f8f3b7cea6f78b9621927fcda6c27221d4"\n        },\n        "provenance.number_provenance_channel_contract_previous_hashes": {\n            "src/suspensionlab/physics/telemetry_dataset.py": "3f30cc4063fd603466cb4c5ad14a2fd0873bf78c236e097d7174f61777ca7df1"\n        },\n        "provenance.number_provenance_handling_confidence_previous_hashes": {\n            "src/suspensionlab/physics/handling_analysis.py": "942d26eab17ff9a6a127c430d19c9893940f66d8dccabb9047d63501db6001d7"\n        },\n        "provenance.number_provenance_handling_why_previous_hashes": {\n            "src/suspensionlab/physics/handling_analysis.py": "fc01b043e005210525959f5be9ce7e36e563ec9f3431016cc52140c15d602551"\n        },\n        "provenance.number_provenance_iso2631_previous_hashes": {\n            "src/suspensionlab/physics/quarter_car.py": "ca776c56d160316cefaeca26dfc63552f3f4fbce576729d31012cbfd1886f021"\n        },\n        "provenance.number_provenance_lapsim_gt3_baseline_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "edff5650a657cf5ea5b01332beff1283a4a6e0bc3388c109bcd6752daaa1101a"\n        },\n        "provenance.number_provenance_twin_aero_powertrain_previous_hashes": {\n            "src/suspensionlab/physics/digital_twin.py": "d5b07a7a064ad9df30753830ece92929ecd51f60610a73536edc38ebfa4bb5b8"\n        },\n        "provenance.number_provenance_twin_holdout_previous_hashes": {\n            "src/suspensionlab/physics/digital_twin.py": "052e076f94d4cf5c13a6cff254a47eb128534d809d867a6351594eaf151611ae"\n        },\n        "provenance.number_provenance_what_changed_previous_hashes": {\n            "src/suspensionlab/physics/handling_analysis.py": "2567cd058f551b8c2a80c17ee8aa00fc8d8f7236c2a0107b2ed38c2d2f1b292d"\n        },\n        "provenance.phase3h1_manifest_previous_hashes": {\n            "docs/phase3h1_frozen_phase3h_manifest.json": "b426e6987c6be6aeee334bf410333be84cc55802448f45b0d28aea891de98bdd"\n        },\n        "provenance.roll_dist_construction_previous_hashes": {\n            "src/suspensionlab/physics/handling_model.py": "619cbae5b250462012b3bd2f01ec2955f6cac636b44290d6ee117516e8912218"\n        },\n        "provenance.v2_phase3_fix_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "4d4aa0f3049b4a97b3143b9dccad2f2a652fbbb481803f97a18f53633ba00d4a"\n        },\n        "provenance.v2_phase3_previous_hashes": {\n            "src/suspensionlab/physics/kinematics.py": "019bb67fca0baae62df77ab1a6c2a947de04a067e31043554931eb27d314d0a5",\n            "src/suspensionlab/physics/lap_sim.py": "d2cf7cdc26b580be458daf3c6d94c63520947ddc8362f3977d88ecdaa804f7f7",\n            "src/suspensionlab/physics/track_geometry.py": "0fa0f18a2ef77f3af0e4f7f40b546b076a378d8c42a1fb02fccaa0345869a9a4"\n        },\n        "provenance.verdict_no_ratio_previous_hashes": {\n            "src/suspensionlab/physics/decision_engine.py": "5603087edeec65131e065ea334dbb6190ae8d04e10ab3497d6e469192ea42def"\n        },\n        "provenance.wave48_previous_hashes": {\n            "src/suspensionlab/physics/kinematics.py": "665ce22771d7f8187be2e575b556fbe26eb246bcba33ccc8f462e654f92c21dc"\n        },\n        "provenance.wave56_previous_hashes": {\n            "src/suspensionlab/physics/parameter_identification.py": "73ffe930e83bac185b86dec07ec4145f32cbcc8ac97dbcbb3fc95044bc7fc11b"\n        },\n        "provenance.wave5a2_previous_hashes": {\n            "src/suspensionlab/physics/ai_engineering_authority.py": "e1f5d237ad8059cbc8a5b71bc907609804f32db870dc147e43d8fe2155c76074",\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "4a7e3de081ba0b2212ba97e4259c80772434a72e02b4c7e734668d4c4d90e690",\n            "src/suspensionlab/physics/full_car.py": "1dce1843b92e2a3b5f899372da105e70dac8f3df9c059d956c55ef19e2789215",\n            "src/suspensionlab/physics/kinematics.py": "f1da154d9f837f362b65372b297fc30218bff6c884d11e21e3a23a1a5009b30b",\n            "src/suspensionlab/physics/lap_sim.py": "5a82950a04a3d1ead55294ea9201b15085231c5b087b239a27e207d0607b4203",\n            "src/suspensionlab/physics/quarter_car.py": "12706a5f3289a8e9f5619b0d6db2dc0a194d919b27fd11fa870e27c6bb166503"\n        },\n        "provenance.wave5a2_review_followup.previous_hashes": {\n            "src/suspensionlab/physics/kinematics.py": "4a9e14689cf64ffd42ac46a1c9b6834053180d45613b17199872945cbc9df054",\n            "src/suspensionlab/physics/kinematics_facade.py": "6bfac5e5af0aa69032c82bfbffa8ef884e4d2d838c783c3fb34a7dd810bc0e99",\n            "src/suspensionlab/physics/kinematics_sensitivity.py": "46cd05fa9911152ddb5c972d0a47dd687cd789e5f4e043bb99990acffa41c454"\n        },\n        "provenance.wave69_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "dfd96552d45a751ffc66bbd19c93fc6b1a3e51fb077aa8dbfdd5a7dc8982b86c"\n        },\n        "provenance.wave6_previous_hashes": {\n            "src/suspensionlab/physics/pareto_optimizer.py": "7f3f8af02e9202f3f120e1c206d6dee31d41192fc0868d0f0c86d7d860ab2244",\n            "src/suspensionlab/physics/provenance.py": "a0e5e842d86fe512e5a0e530edc57cda5236f2e5465425408ed8a5cc2fa4c58d"\n        },\n        "provenance.wave72_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "7801eda48fbcfeb6d0c7df37a20b6bdb08fa72e4fd20eadb1dcb818ae8471834"\n        },\n        "provenance.wave_aero_domain_docstrings_previous_hashes": {\n            "src/suspensionlab/physics/suspension_aero_coupling.py": "dbab6610f2483dc166ebf0d42cd9c8d62718cdeb2662cf50858c62df5f73591b"\n        },\n        "provenance.wave_aero_ride_height_sign_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "f43baa0c8aa02d44874b98acd106b795240c990fc1e1583ba649b01c30511bba"\n        },\n        "provenance.wave_corner_exit_driver_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "d0416a08de614faa6ad1e335fce3e9bef2fdd389a115c5c4708922b8ffbeb682"\n        },\n        "provenance.wave_damper_extrapolation_previous_hashes": {\n            "src/suspensionlab/physics/quarter_car.py": "bcfe64c62e1768d12da2e9c87e57345b3c4c9cc7056cd320102a53f3c580150d"\n        },\n        "provenance.wave_downforce_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "bc409d2a228ca20adf5119502d6c227c5723cb8e998263fbdcccdb4b53e09d90"\n        },\n        "provenance.wave_joint_frontier_solve_previous_hashes": {\n            "tests/apexsim/golden/engine_defaults.json": "e9393308f7e5fa8a84872ec54a4d904652858f116aa3cdb0d486034f4e8e6a8a",\n            "tests/apexsim/test_golden_engine_defaults.py": "291bb84809905883303915bd29d03a6b3a54deb4398521a26f0a31b16b71525e"\n        },\n        "provenance.wave_lateral_balance_yaw_moment_previous_hashes": {\n            "tests/apexsim/golden/engine_defaults.json": "1c47410cf81060acc2c490fde2aaf58f633cbb0ec1f5e9beb6650b0599ccecfc"\n        },\n        "provenance.wave_lateral_transfer_convention_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "097dbcff8d6e8a432f61b90c019558b33e50055608973be1128351cde8baa674"\n        },\n        "provenance.wave_lateral_transfer_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "18493cf205d92d8810258a0a8fbf7b40c40b83a7698b2a281b619dbaf71d550d"\n        },\n        "provenance.wave_lateral_transfer_wheel_lift_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "097dbcff8d6e8a432f61b90c019558b33e50055608973be1128351cde8baa674"\n        },\n        "provenance.wave_open_circuit_no_verdict_previous_hashes": {\n            "src/suspensionlab/physics/lap_sim.py": "a189f9fd63798fe08f031f6c7d3c99ec5868687b3e0f52a521c3615ea1d7be0b"\n        },\n        "provenance.wave_telemetry_units_previous_hashes": {\n            "src/suspensionlab/physics/telemetry_analysis.py": "846bdd34805a321b2e032366431f5811f5ac9694e484993d58b16098cb10da78",\n            "src/suspensionlab/physics/telemetry_parser.py": "a501e3bec2c4742b18810ff5b7861143f2c2046e4087848d77e3b6573abab234"\n        },\n        "provenance.wave_tyre_14dof_utilisation_previous_hashes": {\n            "src/suspensionlab/physics/dynamic_lap_sim.py": "7223439f6bae6f119d4d94ba21fc66013430d6fe2894445618c0990ba495f8ff"\n        },\n        "provenance.wave_tyre_display_truth_previous_hashes": {\n            "src/suspensionlab/physics/authoritative_vehicle_dynamics.py": "556f20f4979dc9cfe1be2a77c61f1391708f73044f2d81698d7e637596e066cc",\n            "src/suspensionlab/physics/digital_twin.py": "85223dce52ade723d68cc4fcc9aff01f76ecf43ca8761ec672f59ac8335be709"\n        },\n        "provenance.wave_tyre_mf52_cliffs_previous_hashes": {\n            "src/suspensionlab/physics/magic_formula.py": "2be0492f1e4c483401c1cd8544381edeb364dd5380e4b8fe9796f613cc627048"\n        }\n    }\n}'

# Cycles that record previous hashes with no reason beside them. Frozen as a list of known gaps
# rather than excused: a new cycle without a note fails, and a cycle that gains one must be removed
# from here so the list cannot describe a problem that no longer exists. Paying these down is
# separate work and is not claimed by this branch.
KNOWN_STALE = {('provenance.frozen_hash_reconciliation_previous_hashes', 'src/suspensionlab/physics/full_car.py'), ('provenance.frozen_hash_reconciliation_previous_hashes', 'src/suspensionlab/physics/half_car.py'), ('provenance.frozen_hash_reconciliation_previous_hashes', 'src/suspensionlab/physics/pareto_optimizer.py'), ('provenance.frozen_hash_reconciliation_previous_hashes', 'src/suspensionlab/physics/track_geometry.py'), ('provenance.frozen_hash_reconciliation_previous_hashes', 'src/suspensionlab/physics/handling_model.py')}


def _blocks(doc):
    out = {}

    def walk(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, dict) and (
                    key == "previous_hashes" or key.endswith("_previous_hashes")
                ):
                    cycle = f"{path}.{key}" if path else key
                    out[cycle] = dict(sorted(value.items()))
                else:
                    walk(value, f"{path}.{key}" if path else key)

    walk(doc)
    return out


def _recorded():
    return {
        name: _blocks(json.loads((ROOT / name).read_text(encoding="utf-8")))
        for name in MANIFESTS
    }


def test_no_recorded_repin_was_removed():
    expected = json.loads(RECORD)
    recorded = _recorded()
    for name, cycles in expected.items():
        for cycle, hashes in cycles.items():
            assert cycle in recorded.get(name, {}), (
                f"{name}: the record of re-pin {cycle!r} is gone. A previous hash that is dropped is "
                "history that can no longer be checked; restore it and its reason."
            )
            for path in hashes:
                assert path in recorded[name][cycle], (
                    f"{name}: {cycle!r} no longer records the previous hash of {path}. "
                    "Re-pins are append-only."
                )


def test_no_recorded_repin_was_altered():
    expected = json.loads(RECORD)
    recorded = _recorded()
    for name, cycles in expected.items():
        for cycle, hashes in cycles.items():
            for path, digest in hashes.items():
                actual = recorded[name][cycle][path]
                assert actual == digest, (
                    f"{name}: {cycle!r} records {path} as {actual[:12]}... but it was recorded as "
                    f"{digest[:12]}.... Rewriting a previous hash defeats the only thing that makes a "
                    "re-pin auditable."
                )


def test_a_new_repin_is_written_into_this_ledger():
    expected = json.loads(RECORD)
    recorded = _recorded()
    for name, cycles in recorded.items():
        for cycle, hashes in cycles.items():
            assert name in expected and cycle in expected[name], (
                f"{name}: re-pin {cycle!r} was recorded without being added to RECORD in this test. "
                "Add it here in the same commit, so the addition shows up twice in the diff."
            )
            for path in hashes:
                assert path in expected[name][cycle], (
                    f"{name}: {cycle!r} records a new previous hash for {path} that this ledger does "
                    "not carry. Add it here."
                )


def test_every_repin_carries_a_note():
    """A previous hash with no words beside it is a number, not a record.

    No exceptions list. The six cycles that had no note when this rule was written were backfilled
    with the truth - that no reason was recorded at the time - rather than with invented reasons, so
    every non-empty record now carries something a reader can check.
    """
    provenance = json.loads(
        (ROOT / "pre_phase4_3_hashes.json").read_text(encoding="utf-8")
    )["provenance"]
    unrecorded = []
    for key, value in provenance.items():
        if not key.endswith("_previous_hashes") or not value:
            continue
        cycle = key[: -len("_previous_hashes")]
        note = provenance.get(f"{cycle}_notes")
        if not isinstance(note, str) or not note.strip():
            unrecorded.append(cycle)
    assert not unrecorded, (
        f"these re-pin cycles record previous hashes with no note beside them: {sorted(unrecorded)}. "
        "Write what moved and why; if it was never written down, say that, which is a fact, rather "
        "than leaving the number alone."
    )


def test_every_manifest_repin_carries_a_reason():
    """The same rule where the record lives in a manifest block instead of a provenance pair."""
    doc = json.loads(
        (ROOT / "docs/phase3h1_frozen_phase3h_manifest.json").read_text(encoding="utf-8")
    )

    def walk(obj, path=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                here = f"{path}.{key}" if path else key
                if key == "previous_hashes" and isinstance(value, dict) and value:
                    reason = obj.get("reason")
                    assert isinstance(reason, str) and reason.strip(), (
                        f"{here} records previous hashes with no reason beside it"
                    )
                else:
                    walk(value, here)

    walk(doc)


def test_a_recorded_predecessor_is_not_still_the_current_pin():
    """A recorded previous hash that is still the pin means the re-pin it describes never landed."""
    recorded = _recorded()
    current = {}
    doc = json.loads((ROOT / "pre_phase4_3_hashes.json").read_text(encoding="utf-8"))
    for section in ("manifests", "physics", "tests"):
        current.update(doc.get(section, {}))
    manifest = json.loads(
        (ROOT / "docs/phase3h1_frozen_phase3h_manifest.json").read_text(encoding="utf-8")
    )
    current.update(manifest["phase3h_artifact_hashes"])
    current.update(manifest["physics_files_sha256"])

    stale = set()
    for name, cycles in recorded.items():
        for cycle, hashes in cycles.items():
            for path, digest in hashes.items():
                pinned = current.get(path) or current.get(path.rsplit("/", 1)[-1])
                if pinned is not None and pinned == digest:
                    stale.add((cycle, path))
    assert not (stale - KNOWN_STALE), (
        "these re-pins record a previous hash that is still the current pin, so the change they "
        f"describe never landed: {sorted(stale - KNOWN_STALE)}"
    )
    assert not (KNOWN_STALE - stale), (
        f"{sorted(KNOWN_STALE - stale)} is no longer stale; remove it from KNOWN_STALE."
    )


def test_the_aero_withdrawal_is_on_the_record_with_its_predecessor():
    doc = json.loads(
        (ROOT / "docs/phase3h1_frozen_phase3h_manifest.json").read_text(encoding="utf-8")
    )
    block = doc["aero_attribution_withdrawal"]
    assert "2026-12-14" in block["timestamp_iso"]
    assert "withdrawn" in block["reason"]
    current = doc["phase3h_artifact_hashes"]
    for name, digest in block["previous_hashes"].items():
        assert name in current, f"the withdrawal records a previous hash for {name}, which is not pinned"
        assert current[name] != digest, (
            f"{name} carries the same hash as its own predecessor: the re-pin did not happen."
        )
