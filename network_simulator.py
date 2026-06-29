"""10% packet-loss simulator comparing XOR FEC and ARQ for multimedia streaming.

Run with default parameters:

    python network_simulator.py

Or override any parameter:

    python network_simulator.py --packets 1000 --packet-size 256 --loss-rate 0.10 --runs 500
"""

from __future__ import annotations

import argparse
import math
import random
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class XorFecResult:
    data_per_block: int
    runs: int
    perfect_runs: int
    average_unrecovered_packets: float
    average_lost_transmissions: float
    overhead_ratio: float

    @property
    def perfect_rate(self) -> float:
        return self.perfect_runs / self.runs


@dataclass(frozen=True)
class ArqResult:
    runs: int
    average_overhead_ratio: float
    average_total_transmissions: float
    average_max_attempts_per_packet: float


def random_packet(rng: random.Random, size: int) -> bytes:
    return rng.randbytes(size)


def xor_payloads(payloads: Iterable[bytes], size: int) -> bytes:
    parity = 0
    for payload in payloads:
        parity ^= int.from_bytes(payload, byteorder="big")
    return parity.to_bytes(size, byteorder="big")


def make_stream(packet_count: int, packet_size: int, rng: random.Random) -> list[bytes]:
    return [random_packet(rng, packet_size) for _ in range(packet_count)]


def transmit(payload: bytes, loss_rate: float, rng: random.Random) -> bytes | None:
    return None if rng.random() < loss_rate else payload


def recover_xor_block(
    data_packets: list[bytes],
    parity_packet: bytes,
    loss_rate: float,
    rng: random.Random,
) -> tuple[list[bytes | None], int]:
    """Send k data packets plus one XOR parity packet and recover up to one loss."""
    received_data = [transmit(packet, loss_rate, rng) for packet in data_packets]
    received_parity = transmit(parity_packet, loss_rate, rng)
    lost_transmissions = sum(packet is None for packet in received_data)
    lost_transmissions += 1 if received_parity is None else 0
    missing = [i for i, packet in enumerate(received_data) if packet is None]
    if not missing:
        return received_data, lost_transmissions

    if len(missing) == 1 and received_parity is not None:
        known_packets = [
            packet for packet in received_data
            if packet is not None
        ]
        recovered_packet = xor_payloads([received_parity, *known_packets], len(parity_packet))
        recovered = list(received_data)
        recovered[missing[0]] = recovered_packet
        return recovered, lost_transmissions
    return received_data, lost_transmissions


def simulate_xor_fec(
    *,
    packet_count: int,
    packet_size: int,
    loss_rate: float,
    data_per_block: int,
    runs: int,
    seed: int,
) -> XorFecResult:
    perfect_runs = 0
    total_unrecovered = 0
    total_lost_transmissions = 0
    blocks = math.ceil(packet_count / data_per_block)
    for run_index in range(runs):
        rng = random.Random(seed + run_index)
        original = make_stream(packet_count, packet_size, rng)
        recovered_stream: list[bytes | None] = []
        for start in range(0, packet_count, data_per_block):
            block = original[start:start + data_per_block]
            parity = xor_payloads(block, packet_size)
            recovered, lost = recover_xor_block(block, parity, loss_rate, rng)
            recovered_stream.extend(recovered)
            total_lost_transmissions += lost
        recovered_stream = recovered_stream[:packet_count]
        unrecovered = sum(
            recovered is None or recovered != expected
            for recovered, expected in zip(recovered_stream, original)
        )
        total_unrecovered += unrecovered
        if unrecovered == 0:
            perfect_runs += 1
    return XorFecResult(
        data_per_block=data_per_block,
        runs=runs,
        perfect_runs=perfect_runs,
        average_unrecovered_packets=total_unrecovered / runs,
        average_lost_transmissions=total_lost_transmissions / runs,
        overhead_ratio=blocks / packet_count,
    )


def simulate_arq(
    *,
    packet_count: int,
    loss_rate: float,
    runs: int,
    seed: int,
) -> ArqResult:
    total_transmissions = 0
    total_max_attempts = 0
    for run_index in range(runs):
        rng = random.Random(seed + 100_000 + run_index)
        run_transmissions = 0
        max_attempts = 1
        for _ in range(packet_count):
            attempts = 0
            while True:
                attempts += 1
                run_transmissions += 1
                if rng.random() >= loss_rate:
                    break
            max_attempts = max(max_attempts, attempts)
        total_transmissions += run_transmissions
        total_max_attempts += max_attempts
    average_total_transmissions = total_transmissions / runs
    return ArqResult(
        runs=runs,
        average_overhead_ratio=(average_total_transmissions - packet_count) / packet_count,
        average_total_transmissions=average_total_transmissions,
        average_max_attempts_per_packet=total_max_attempts / runs,
    )


def ideal_mds_block_failure_probability(data_packets: int, parity_packets: int, loss_rate: float) -> float:
    """Failure probability for an ideal erasure code that repairs any r losses in k+r packets."""
    total_packets = data_packets + parity_packets
    return sum(
        math.comb(total_packets, losses)
        * (loss_rate ** losses)
        * ((1 - loss_rate) ** (total_packets - losses))
        for losses in range(parity_packets + 1, total_packets + 1)
    )


def find_minimum_mds_overhead(
    *,
    packet_count: int,
    data_packets: int,
    loss_rate: float,
    target_stream_success: float,
) -> tuple[int, float, float]:
    blocks = math.ceil(packet_count / data_packets)
    for parity_packets in range(1, data_packets * 3 + 1):
        block_failure = ideal_mds_block_failure_probability(data_packets, parity_packets, loss_rate)
        stream_success = (1 - block_failure) ** blocks
        if stream_success >= target_stream_success:
            return parity_packets, parity_packets / data_packets, stream_success
    raise ValueError("No parity budget found in the search range.")


def pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="10% packet-loss simulator comparing XOR FEC and ARQ."
    )
    parser.add_argument("--packets", type=int, default=1000)
    parser.add_argument("--packet-size", type=int, default=256)
    parser.add_argument("--loss-rate", type=float, default=0.10)
    parser.add_argument("--runs", type=int, default=500)
    parser.add_argument("--seed", type=int, default=20260518)
    args = parser.parse_args()

    print("Network simulator: FEC vs ARQ")
    print(f"Packets: {args.packets}")
    print(f"Packet size: {args.packet_size} bytes")
    print(f"Independent packet loss: {pct(args.loss_rate)}")
    print(f"Monte Carlo runs: {args.runs}")
    print()
    print("Unprotected baseline")
    print(f"- Expected lost packets per run: {args.packets * args.loss_rate:.1f}")
    print("- Perfect reconstruction: impossible unless no packet is lost")
    print()

    arq = simulate_arq(
        packet_count=args.packets,
        loss_rate=args.loss_rate,
        runs=args.runs,
        seed=args.seed,
    )
    print("ARQ with unlimited retries")
    print(f"- Average total transmissions: {arq.average_total_transmissions:.1f}")
    print(f"- Average extra transmissions / overhead: {pct(arq.average_overhead_ratio)}")
    print(f"- Average worst packet attempt count per run: {arq.average_max_attempts_per_packet:.2f}")
    print("- Reconstruction: perfect, but delayed packets wait for retransmission")
    print()

    print("XOR FEC: k data packets + 1 parity packet")
    print("k | overhead | perfect runs | avg unrecovered packets | avg lost transmissions")
    print("--|----------|--------------|-------------------------|-----------------------")
    for data_per_block in (4, 5, 8, 10):
        result = simulate_xor_fec(
            packet_count=args.packets,
            packet_size=args.packet_size,
            loss_rate=args.loss_rate,
            data_per_block=data_per_block,
            runs=args.runs,
            seed=args.seed,
        )
        print(
            f"{data_per_block} | "
            f"{pct(result.overhead_ratio)} | "
            f"{result.perfect_runs}/{result.runs} ({pct(result.perfect_rate)}) | "
            f"{result.average_unrecovered_packets:.2f} | "
            f"{result.average_lost_transmissions:.2f}"
        )
    print()

    print("Ideal Reed-Solomon/MDS-style FEC budget for k=10")
    print("target stream success | parity packets | overhead | estimated success")
    print("----------------------|----------------|----------|------------------")
    for target in (0.95, 0.99, 0.999):
        parity, overhead, success = find_minimum_mds_overhead(
            packet_count=args.packets,
            data_packets=10,
            loss_rate=args.loss_rate,
            target_stream_success=target,
        )
        print(f"{pct(target)} | {parity} | {pct(overhead)} | {pct(success)}")


if __name__ == "__main__":
    main()
