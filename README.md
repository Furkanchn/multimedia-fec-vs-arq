# Error Resilience in Multimedia Streaming: FEC vs. ARQ

> Multimedia term project — a Python network simulator that compares **Forward Error Correction (FEC)** and **Automatic Repeat Request (ARQ)** under 10% random packet loss, with an overhead analysis and a written report.

![Language](https://img.shields.io/badge/Python-3.9%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-none%20(stdlib%20only)-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

> 🇹🇷 **Türkçe özet:** Bu proje, %10 paket kaybı olan bir ağda video/ses akışında kayıpları kurtarmak için kullanılan iki yöntemi karşılaştırır: **FEC** (gönderici önceden yedek/parite verisi yollar) ve **ARQ** (alıcı kayıp paketi ister, gönderici yeniden yollar). `network_simulator.py` her iki yöntemi de simüle eder, ek bant genişliği maliyetini (overhead) hesaplar ve akışın hayatta kalan paketlerden tekrar kurulup kurulamadığını ölçer. Çalıştırmak için aşağıdaki [How to run](#how-to-run) bölümüne bakın.

---

## Problem

Multimedia streaming is sensitive to packet loss because video and audio frames must arrive before their playback deadlines. On a lossy network such as crowded Wi-Fi, missing packets can cause visible artifacts, skipped frames, buffering, or playback freezes. This project compares two common recovery methods:

- **Forward Error Correction (FEC)** — the sender transmits extra repair data *before* loss is known.
- **Automatic Repeat Request (ARQ)** — the receiver reports missing packets and the sender retransmits them.

The goal is to evaluate how these methods behave under **10% random packet loss**, how much overhead they add, and whether the original stream can be reconstructed from the packets that survive.

## Background

**FEC is proactive.** The sender spends extra bandwidth up front so the receiver can repair some losses without waiting for a retransmission. This makes FEC attractive for low-latency streaming because it avoids the round-trip delay of asking for a missing packet.

**ARQ is reactive.** The receiver detects a missing packet, sends feedback such as a NACK, and the sender retransmits it. ARQ can be bandwidth-efficient because it only sends repair data when loss actually happens, but it requires enough latency budget for the request and retransmission to arrive before playback.

Low-latency systems often use **hybrid, adaptive** behavior (e.g. WebRTC, SRT, QUIC-based media): a little FEC for immediate repair, selective retransmission for important packets that can still arrive on time, plus congestion control and bitrate adaptation.

## Method

The simulator uses a stream of **1000 packets, each 256 bytes**. Every transmitted packet is independently dropped with probability **0.10**. Three cases are evaluated:

1. **No protection** — the receiver only gets packets that survive the network. Any lost packet means the stream cannot be perfectly reconstructed.
2. **XOR FEC** — the sender groups `k` data packets and sends one XOR parity packet. If at most one packet in the block is missing, the receiver reconstructs it by XORing the parity with the surviving packets. Two or more losses in the same block cannot be repaired by this simple scheme.
3. **ARQ with unlimited retries** — a packet is retransmitted until it arrives. This gives perfect reconstruction in the model, but the price is delay.

All experiments use **Monte Carlo simulation with 500 runs** and a fixed random seed, so results are reproducible.

## Repository structure

```
multimedia-fec-vs-arq/
├── network_simulator.py   # The simulator (XOR FEC, ARQ, ideal-MDS estimate)
├── README.md              # This file
├── requirements.txt       # No third-party dependencies (Python standard library only)
├── LICENSE                # MIT
└── docs/
    └── Multimedia_Term_Project_Report.pdf   # Full written report
```

## Requirements

- **Python 3.9 or newer** (uses `random.Random.randbytes`, introduced in 3.9).
- **No third-party packages** — only the Python standard library (`argparse`, `math`, `random`, `dataclasses`, `typing`).

## How to run

```bash
python network_simulator.py
```

Optional parameters:

```bash
python network_simulator.py --packets 1000 --packet-size 256 --loss-rate 0.10 --runs 500
```

| Flag | Default | Meaning |
|------|---------|---------|
| `--packets` | `1000` | Number of packets in the stream |
| `--packet-size` | `256` | Packet payload size in bytes |
| `--loss-rate` | `0.10` | Independent per-packet drop probability |
| `--runs` | `500` | Monte Carlo runs |
| `--seed` | `20260518` | Random seed (for reproducible output) |

## Results

Simulation setup: **1000 packets · 256 bytes · 10% loss · 500 Monte Carlo runs**.

### ARQ (unlimited retries)

| Metric | Result |
|--------|--------|
| Average total transmissions | 1111.7 |
| Average extra transmissions / overhead | 11.17% |
| Average worst packet attempt count per run | 3.76 |
| Reconstruction | Perfect in this model |

ARQ's overhead is close to the theoretical value `p / (1 − p) = 0.1 / 0.9 ≈ 11.11%`. The catch is timing: lost packets wait for retransmission, so playback can freeze if the latency budget is too small.

### XOR FEC (`k` data packets + 1 parity)

| k | Overhead | Perfect runs | Avg unrecovered packets |
|---|----------|--------------|--------------------------|
| 4 | 25.00% | 0 / 500 | 35.01 |
| 5 | 20.00% | 0 / 500 | 40.98 |
| 8 | 12.50% | 0 / 500 | 57.83 |
| 10 | 10.00% | 0 / 500 | 65.68 |

XOR FEC repairs isolated single-packet losses, but it is **not strong enough to guarantee a full 1000-packet stream at 10% loss**. A larger `k` lowers overhead but makes each parity packet protect a bigger block, so multi-loss blocks become more likely.

### Ideal Reed-Solomon / MDS-style FEC estimate (k = 10)

For a stronger erasure code where any `r` losses in a `k + r` block can be repaired:

| Target stream success | Parity packets / 10 data | Overhead | Estimated success |
|-----------------------|--------------------------|----------|-------------------|
| 95.00% | 6 | 60.00% | 95.08% |
| 99.00% | 8 | 80.00% | 99.79% |
| 99.90% | 9 | 90.00% | 99.96% |

Making freezing extremely unlikely with FEC alone can require very high overhead. A strict "never freezes" guarantee is impossible under arbitrary packet loss unless the system assumes a maximum loss pattern or uses retransmission/buffering.

## Conclusion

For the simulated 10% packet-loss network, **ARQ** reconstructs the stream with about **11.17% extra transmissions** but adds delay. **XOR FEC** adds a fixed **10–25% overhead** in the tested settings but cannot perfectly reconstruct the stream because it cannot repair multiple losses in the same block. A stronger Reed-Solomon-style code improves reliability greatly, but the overhead needed for near-freeze-free playback can be very high.

**Main takeaway:** error resilience for low-latency multimedia should not rely on a single mechanism. A balanced system combines adaptive FEC, selective retransmission, congestion control, and bitrate adaptation.

## References

- RFC 5109 — RTP Payload Format for Generic Forward Error Correction: <https://www.rfc-editor.org/rfc/rfc5109>
- RFC 4588 — RTP Retransmission Payload Format: <https://www.rfc-editor.org/rfc/rfc4588>
- RFC 4585 — Extended RTP Profile for RTCP-Based Feedback: <https://www.ietf.org/rfc/rfc4585>
- RFC 8834 — Media Transport and Use of RTP in WebRTC: <https://www.ietf.org/rfc/rfc8834.html>
- RFC 9002 — QUIC Loss Detection and Congestion Control: <https://www.rfc-editor.org/rfc/rfc9002.html>
- Haivision SRT FAQ — packet loss and recovery: <https://doc.haivision.com/SRT/1.5.4/Haivision/frequently-asked-questions>

## License

Released under the [MIT License](LICENSE). You are free to remove or change this if your course requires a different policy.
