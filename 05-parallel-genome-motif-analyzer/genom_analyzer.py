"""
Parallel Genome Motif Analyzer (MPI)
Course: CMPE 300 - Analysis of Algorithms (Boğaziçi University)
Author: Yiğit Sarp Avcı

Description:
    Reads raw DNA sequences and target motifs, cleans every sequence, counts
    approximate motif occurrences (Hamming distance <= 1) and reports the
    Total Motif Frequency (TMF) and Sequence Prevalence (SP) of each motif.
    The same analysis can be run with three MPI communication patterns:
        - Pattern #1: Dynamic Task Pool
        - Pattern #2: 3-Stage Linear Pipeline
        - Pattern #3: Multiple Independent Parallel Pipelines
    Only blocking point-to-point calls are used for communication
    (comm.send / comm.recv together with MPI.Status); there are no collective
    or non-blocking operations anywhere in the program.

Usage:
    mpiexec -n <P> python genom_analyzer.py --seq sequences.txt --motifs motifs.txt --pattern <1|2|3>
"""

import argparse
import sys
from mpi4py import MPI


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# Valid DNA nucleotide bases retained during preprocessing.
VALID_BASES = frozenset(("A", "C", "G", "T"))

# Maximum allowed Hamming distance (mismatches) for a substring to match a motif.
MISMATCH_THRESHOLD = 1

# Divisor in [5, 15] used to determine chunk sizes in pipeline patterns (#2 and #3).
# With 10, the 120 sample sequences become 10 packets of 12 sequences: enough
# packets to keep all three stages busy, while each packet is still large enough
# that the per-message overhead stays small compared to the work inside it.
PIPELINE_CHUNK_DIVISOR = 10

# MPI message tags for point-to-point communication.
TAG_CONFIG = 10   # Manager -> Worker configuration data (motifs list or motif count)
TAG_TASK = 20     # Work payload (raw sequence, chunk of sequences, or fingerprint chunk)
TAG_RESULT = 30   # Worker -> Manager computed results (fingerprint vector or TMF/SP pair)
TAG_STOP = 40     # Termination sentinel indicating no further tasks will be sent


# ---------------------------------------------------------------------------
# Input / Output Utilities
# ---------------------------------------------------------------------------

def load_sequences(file_path):
    """
    Read raw DNA sequences from the input file.

    Each non-empty line has the format:
        <SEQ_ID> <RAW_DNA_SEQUENCE>
    Only the raw DNA sequence portion (excluding <SEQ_ID>) is extracted so that
    characters inside the organism identifier are never mistaken for DNA bases.

    Args:
        file_path (str): Path to sequences.txt.

    Returns:
        list[str]: List of raw DNA sequence strings, one per organism.
    """
    raw_sequences = []
    with open(file_path, "r", encoding="utf-8") as seq_file:
        for line in seq_file:
            # Strip leading/trailing whitespace and skip any blank lines.
            stripped_line = line.strip()
            if not stripped_line:
                continue
            # Split only once so the organism ID (<SEQ_ID>) is separated from
            # the raw nucleotide string (which may itself contain spaces).
            parts = stripped_line.split(maxsplit=1)
            raw_dna = parts[1] if len(parts) > 1 else ""
            raw_sequences.append(raw_dna)
    return raw_sequences


def load_motifs(file_path):
    """
    Read target genetic motifs from the input file, preserving exact line order.

    Args:
        file_path (str): Path to motifs.txt.

    Returns:
        list[str]: Ordered list of uppercase motif strings.
    """
    motifs = []
    with open(file_path, "r", encoding="utf-8") as motif_file:
        for line in motif_file:
            motif = line.strip().upper()
            if motif:
                motifs.append(motif)
    return motifs


def format_and_print_results(motifs, tmf_vector, sp_vector):
    """
    Print global Total Motif Frequency (TMF) and Sequence Prevalence (SP)
    in the exact format required by the specification.

    Args:
        motifs (list[str]): Ordered list of motif patterns.
        tmf_vector (list[int]): Total match count per motif across all organisms.
        sp_vector (list[int]): Number of organisms containing each motif at least once.
    """
    # Build the Total Motif Frequency (TMF) section in the exact motif order.
    output_lines = ["Total Motif Frequency (TMF)"]
    for motif, total_frequency in zip(motifs, tmf_vector):
        output_lines.append(f"{motif}: {total_frequency}")

    # Insert the required blank separator line before Sequence Prevalence (SP).
    output_lines.append("")
    output_lines.append("Sequence Prevalence (SP)")
    for motif, sequence_prevalence in zip(motifs, sp_vector):
        output_lines.append(f"{motif}: {sequence_prevalence}")

    # Print everything with one call so the lines can never be interleaved
    # with anything else written to stdout. Only Rank 0 calls this function.
    print("\n".join(output_lines))


# ---------------------------------------------------------------------------
# Core DNA Sequence Analysis Functions
# ---------------------------------------------------------------------------

def preprocess_sequence(raw_sequence):
    """
    Clean a raw DNA string by removing whitespace, punctuation, and ambiguous
    characters (such as N or X) and converting all valid bases (A, C, G, T)
    to uppercase.

    Args:
        raw_sequence (str): Uncleaned nucleotide string.

    Returns:
        str: Uppercase string containing only characters in {'A', 'C', 'G', 'T'}.
    """
    return "".join(char for char in raw_sequence.upper() if char in VALID_BASES)


def count_motif_matches(clean_sequence, motif, max_mismatches=MISMATCH_THRESHOLD):
    """
    Count how many length-L substrings of a preprocessed DNA sequence match
    the target motif within a Hamming distance threshold of max_mismatches.

    Slides a window of length L one character at a time from left to right.
    Uses early termination inside the inner comparison loop once mismatches
    exceed max_mismatches.

    Args:
        clean_sequence (str): Preprocessed uppercase DNA sequence.
        motif (str): Target motif of length L.
        max_mismatches (int): Maximum allowed Hamming distance (default: 1).

    Returns:
        int: Total number of matching window positions.
    """
    seq_length = len(clean_sequence)
    motif_length = len(motif)

    # A motif cannot match if it is empty or longer than the cleaned DNA string.
    if motif_length == 0 or seq_length < motif_length:
        return 0

    match_count = 0
    # Total number of contiguous length-L windows in a string of length seq_length.
    num_windows = seq_length - motif_length + 1

    # Slide the window one nucleotide at a time from left to right.
    for start_idx in range(num_windows):
        mismatches = 0
        # Compare character-by-character to compute Hamming distance d_H(X, Y).
        for offset in range(motif_length):
            if clean_sequence[start_idx + offset] != motif[offset]:
                mismatches += 1
                # Early exit: once mismatches exceed k (1), this window cannot match.
                if mismatches > max_mismatches:
                    break
        # Count both exact matches (0 mismatches) and near matches (<= k mismatches).
        if mismatches <= max_mismatches:
            match_count += 1

    return match_count


def compute_fingerprint_vector(clean_sequence, motifs):
    """
    Compute the Genetic Fingerprint Vector V_i of length M for a single organism,
    preserving the exact motif order from motifs.txt.

    Args:
        clean_sequence (str): Preprocessed DNA sequence.
        motifs (list[str]): Ordered list of M target motifs.

    Returns:
        list[int]: Fingerprint vector where entry j is the match count for motifs[j].
    """
    return [count_motif_matches(clean_sequence, motif) for motif in motifs]


def accumulate_fingerprint(tmf_vector, sp_vector, fingerprint_vector):
    """
    Update TMF and SP accumulators in place using one organism's fingerprint vector.

    Args:
        tmf_vector (list[int]): Running sum of motif match counts across organisms.
        sp_vector (list[int]): Running count of organisms with > 0 matches per motif.
        fingerprint_vector (list[int]): Single organism's fingerprint vector.
    """
    for motif_idx, match_count in enumerate(fingerprint_vector):
        if match_count > 0:
            # Add this organism's match count to Total Motif Frequency (TMF).
            tmf_vector[motif_idx] += match_count
            # Increment Sequence Prevalence (SP) since this organism has >= 1 match.
            sp_vector[motif_idx] += 1


# ---------------------------------------------------------------------------
# Partitioning / Chunking Helpers
# ---------------------------------------------------------------------------

def split_into_chunks(items, divisor=PIPELINE_CHUNK_DIVISOR):
    """
    Split a list of items into packets using a chunk size determined by dividing
    the total number of items by `divisor` (chosen in [5, 15]).

    Args:
        items (list): Sequence list to divide into packets.
        divisor (int): Target number of chunks (default: 10).

    Returns:
        list[list]: List of non-empty packets.
    """
    total_items = len(items)
    if total_items == 0:
        return []

    # Use ceiling division (at least 1) so the chunk size matches N / divisor
    # cleanly (e.g., 120 / 10 = 12 sequences per packet) and handles small N.
    chunk_size = max(1, (total_items + divisor - 1) // divisor)
    return [items[idx : idx + chunk_size] for idx in range(0, total_items, chunk_size)]


def partition_into_blocks(items, num_blocks):
    """
    Divide a list of items into `num_blocks` contiguous blocks of as equal size
    as possible (sizes differ by at most 1).

    Args:
        items (list): Full list of DNA sequences.
        num_blocks (int): Number of parallel pipelines.

    Returns:
        list[list]: List of `num_blocks` blocks (one per pipeline).
    """
    total_items = len(items)
    # Every pipeline receives at least base_size sequences; the first `remainder`
    # pipelines receive one extra sequence so no organism is dropped.
    base_size = total_items // num_blocks
    remainder = total_items % num_blocks

    blocks = []
    start_idx = 0
    for block_idx in range(num_blocks):
        block_size = base_size + (1 if block_idx < remainder else 0)
        blocks.append(items[start_idx : start_idx + block_size])
        start_idx += block_size
    return blocks


# ---------------------------------------------------------------------------
# Reusable Pipeline Stage Workers (Shared by Pattern #2 and Pattern #3)
# ---------------------------------------------------------------------------

def run_preprocessor_stage(comm, upstream_rank, downstream_rank):
    """
    Stage 1 (Preprocessor) worker for linear and parallel pipelines.
    Receives raw sequence packets from upstream_rank, preprocesses every
    sequence in each packet, and forwards cleaned packets to downstream_rank.
    """
    status = MPI.Status()
    while True:
        # Block until the next raw sequence packet (or TAG_STOP) arrives from Manager.
        packet = comm.recv(source=upstream_rank, tag=MPI.ANY_TAG, status=status)
        if status.Get_tag() == TAG_STOP:
            # Propagate termination sentinel to the next pipeline stage (Matcher).
            comm.send(None, dest=downstream_rank, tag=TAG_STOP)
            break

        # Clean every raw DNA string in the packet and forward to the Matcher stage.
        cleaned_packet = [preprocess_sequence(raw_seq) for raw_seq in packet]
        comm.send(cleaned_packet, dest=downstream_rank, tag=TAG_TASK)


def run_matcher_stage(comm, manager_rank, upstream_rank, downstream_rank):
    """
    Stage 2 (Matcher) worker for linear and parallel pipelines.
    Receives target motifs from manager_rank, then processes cleaned packets
    from upstream_rank by computing fingerprint vectors and forwarding them
    to downstream_rank.
    """
    # Receive the ordered list of target motifs from the Manager once at startup.
    motifs = comm.recv(source=manager_rank, tag=TAG_CONFIG)
    status = MPI.Status()

    while True:
        # Block until the next cleaned packet (or TAG_STOP) arrives from Preprocessor.
        cleaned_packet = comm.recv(source=upstream_rank, tag=MPI.ANY_TAG, status=status)
        if status.Get_tag() == TAG_STOP:
            # Propagate termination sentinel to the Aggregator stage.
            comm.send(None, dest=downstream_rank, tag=TAG_STOP)
            break

        # Compute Genetic Fingerprint Vectors for all organisms in this packet.
        fingerprint_packet = [
            compute_fingerprint_vector(clean_seq, motifs)
            for clean_seq in cleaned_packet
        ]
        # Forward the resulting fingerprint vectors downstream to the Aggregator.
        comm.send(fingerprint_packet, dest=downstream_rank, tag=TAG_TASK)


def run_aggregator_stage(comm, manager_rank, upstream_rank):
    """
    Stage 3 (Aggregator) worker for linear and parallel pipelines.
    Receives motif count from manager_rank, accumulates fingerprint vectors
    across all packets from upstream_rank, and sends final (or partial)
    TMF and SP vectors back to manager_rank upon receiving TAG_STOP.
    """
    # Receive motif count M from Manager to pre-allocate TMF and SP accumulators.
    num_motifs = comm.recv(source=manager_rank, tag=TAG_CONFIG)
    tmf_vector = [0] * num_motifs
    sp_vector = [0] * num_motifs
    status = MPI.Status()

    while True:
        # Block until the next packet of fingerprint vectors (or TAG_STOP) arrives.
        fingerprint_packet = comm.recv(source=upstream_rank, tag=MPI.ANY_TAG, status=status)
        if status.Get_tag() == TAG_STOP:
            break

        # Accumulate TMF and SP across every organism vector in the received packet.
        for fingerprint in fingerprint_packet:
            accumulate_fingerprint(tmf_vector, sp_vector, fingerprint)

    # All packets for this pipeline are finished; return (TMF, SP) to Manager.
    comm.send((tmf_vector, sp_vector), dest=manager_rank, tag=TAG_RESULT)


# ---------------------------------------------------------------------------
# Pattern #1: Dynamic Task Pool
# ---------------------------------------------------------------------------

def run_pattern_1(comm, rank, size, seq_path, motifs_path):
    """
    Execute Pattern #1 (Dynamic Task Pool).

    Rank 0 (Manager) dynamically dispatches one DNA sequence at a time to
    Workers 1..P-1. Whenever a worker returns a fingerprint vector, the Manager
    immediately assigns it the next remaining sequence. Once the pool is empty,
    the Manager sends TAG_STOP to all workers and prints global TMF and SP.
    """
    if rank == 0:
        raw_sequences = load_sequences(seq_path)
        motifs = load_motifs(motifs_path)
        num_sequences = len(raw_sequences)
        num_motifs = len(motifs)

        global_tmf = [0] * num_motifs
        global_sp = [0] * num_motifs

        # Distribute target motifs to every worker via point-to-point send.
        for worker_rank in range(1, size):
            comm.send(motifs, dest=worker_rank, tag=TAG_CONFIG)

        # Initial assignment: send 1 DNA sequence to each worker (or STOP if pool exhausted).
        next_seq_idx = 0
        active_workers = 0
        for worker_rank in range(1, size):
            if next_seq_idx < num_sequences:
                comm.send(raw_sequences[next_seq_idx], dest=worker_rank, tag=TAG_TASK)
                next_seq_idx += 1
                active_workers += 1
            else:
                comm.send(None, dest=worker_rank, tag=TAG_STOP)

        # Dynamic scheduling loop: collect results and immediately dispatch next task.
        status = MPI.Status()
        while active_workers > 0:
            # Accept the next completed fingerprint vector from whichever worker finishes first.
            fingerprint = comm.recv(source=MPI.ANY_SOURCE, tag=TAG_RESULT, status=status)
            worker_rank = status.Get_source()
            accumulate_fingerprint(global_tmf, global_sp, fingerprint)

            if next_seq_idx < num_sequences:
                # Immediately feed the idle worker the next available sequence from the pool.
                comm.send(raw_sequences[next_seq_idx], dest=worker_rank, tag=TAG_TASK)
                next_seq_idx += 1
            else:
                # Pool is empty: instruct this worker to terminate and decrement active count.
                comm.send(None, dest=worker_rank, tag=TAG_STOP)
                active_workers -= 1

        # All workers have terminated and global metrics are complete; print output.
        format_and_print_results(motifs, global_tmf, global_sp)
    else:
        # Worker process: receive motifs once, then process sequences until TAG_STOP.
        motifs = comm.recv(source=0, tag=TAG_CONFIG)
        status = MPI.Status()

        while True:
            raw_seq = comm.recv(source=0, tag=MPI.ANY_TAG, status=status)
            if status.Get_tag() == TAG_STOP:
                break

            # Preprocess the assigned DNA sequence and compute its fingerprint vector.
            clean_seq = preprocess_sequence(raw_seq)
            fingerprint = compute_fingerprint_vector(clean_seq, motifs)
            # Send the fingerprint vector back to Rank 0 and loop for the next assignment.
            comm.send(fingerprint, dest=0, tag=TAG_RESULT)


# ---------------------------------------------------------------------------
# Pattern #2: 3-Stage Linear Pipeline
# ---------------------------------------------------------------------------

def run_pattern_2(comm, rank, seq_path, motifs_path):
    """
    Execute Pattern #2 (3-Stage Linear Pipeline) with exactly 4 processes:
        - Rank 0: Manager
        - Rank 1: Worker 1 (Preprocessor)
        - Rank 2: Worker 2 (Matcher)
        - Rank 3: Worker 3 (Aggregator)
    """
    if rank == 0:
        raw_sequences = load_sequences(seq_path)
        motifs = load_motifs(motifs_path)

        # Send motifs to Matcher (Rank 2) and motif count to Aggregator (Rank 3).
        comm.send(motifs, dest=2, tag=TAG_CONFIG)
        comm.send(len(motifs), dest=3, tag=TAG_CONFIG)

        # Partition sequences into packets and feed them sequentially into Worker 1.
        packets = split_into_chunks(raw_sequences, divisor=PIPELINE_CHUNK_DIVISOR)
        for packet in packets:
            comm.send(packet, dest=1, tag=TAG_TASK)

        # Signal end of stream to Worker 1; sentinel cascades through the pipeline.
        comm.send(None, dest=1, tag=TAG_STOP)

        # Receive final global TMF and SP from Worker 3 (Aggregator).
        global_tmf, global_sp = comm.recv(source=3, tag=TAG_RESULT)
        format_and_print_results(motifs, global_tmf, global_sp)

    elif rank == 1:
        run_preprocessor_stage(comm, upstream_rank=0, downstream_rank=2)
    elif rank == 2:
        run_matcher_stage(comm, manager_rank=0, upstream_rank=1, downstream_rank=3)
    elif rank == 3:
        run_aggregator_stage(comm, manager_rank=0, upstream_rank=2)


# ---------------------------------------------------------------------------
# Pattern #3: Multiple Independent Parallel Pipelines
# ---------------------------------------------------------------------------

def run_pattern_3(comm, rank, size, seq_path, motifs_path):
    """
    Execute Pattern #3 (Multiple Independent Parallel Pipelines) with 1 + 3i
    processes (i >= 2):
        - Rank 0: Manager
        - For pipeline p in 0..i-1:
            * Rank 3*p + 1: Preprocessor
            * Rank 3*p + 2: Matcher
            * Rank 3*p + 3: Aggregator
    """
    num_pipelines = (size - 1) // 3

    if rank == 0:
        raw_sequences = load_sequences(seq_path)
        motifs = load_motifs(motifs_path)
        num_motifs = len(motifs)

        # Send configuration (motifs / motif count) to each pipeline's Matcher & Aggregator.
        for pipeline_idx in range(num_pipelines):
            matcher_rank = 3 * pipeline_idx + 2
            aggregator_rank = 3 * pipeline_idx + 3
            comm.send(motifs, dest=matcher_rank, tag=TAG_CONFIG)
            comm.send(num_motifs, dest=aggregator_rank, tag=TAG_CONFIG)

        # Stage 1 partitioning: divide all sequences into one large block per pipeline.
        pipeline_blocks = partition_into_blocks(raw_sequences, num_pipelines)

        # Stage 2 partitioning: split each pipeline's block into micro-chunks.
        pipeline_micro_chunks = [
            split_into_chunks(block, divisor=PIPELINE_CHUNK_DIVISOR)
            for block in pipeline_blocks
        ]

        # Send micro-chunks round-robin (chunk 0 to every pipeline, then chunk 1, ...)
        # so that every pipeline gets work right away instead of waiting until the
        # Manager has finished sending all chunks of the previous pipelines.
        max_chunks = max((len(chunks) for chunks in pipeline_micro_chunks), default=0)
        for chunk_idx in range(max_chunks):
            for pipeline_idx in range(num_pipelines):
                if chunk_idx < len(pipeline_micro_chunks[pipeline_idx]):
                    preprocessor_rank = 3 * pipeline_idx + 1
                    comm.send(
                        pipeline_micro_chunks[pipeline_idx][chunk_idx],
                        dest=preprocessor_rank,
                        tag=TAG_TASK,
                    )

        # Signal end of stream to every pipeline's Preprocessor.
        for pipeline_idx in range(num_pipelines):
            preprocessor_rank = 3 * pipeline_idx + 1
            comm.send(None, dest=preprocessor_rank, tag=TAG_STOP)

        # Collect and merge partial TMF and SP vectors from each pipeline's Aggregator.
        global_tmf = [0] * num_motifs
        global_sp = [0] * num_motifs
        status = MPI.Status()

        # Pipelines finish in an unpredictable order, so accept results from any
        # Aggregator. Only Aggregators send TAG_RESULT in this pattern, and since
        # pipelines work on disjoint sets of organisms, both TMF and SP can simply
        # be added element-wise.
        for _ in range(num_pipelines):
            partial_tmf, partial_sp = comm.recv(
                source=MPI.ANY_SOURCE,
                tag=TAG_RESULT,
                status=status,
            )
            for motif_idx in range(num_motifs):
                global_tmf[motif_idx] += partial_tmf[motif_idx]
                global_sp[motif_idx] += partial_sp[motif_idx]

        format_and_print_results(motifs, global_tmf, global_sp)

    else:
        # Determine which pipeline and stage this worker belongs to.
        pipeline_idx = (rank - 1) // 3
        stage_offset = (rank - 1) % 3
        base_rank = 3 * pipeline_idx + 1

        if stage_offset == 0:
            # Stage 1: Preprocessor (Manager -> Preprocessor -> Matcher)
            run_preprocessor_stage(comm, upstream_rank=0, downstream_rank=base_rank + 1)
        elif stage_offset == 1:
            # Stage 2: Matcher (Preprocessor -> Matcher -> Aggregator)
            run_matcher_stage(
                comm,
                manager_rank=0,
                upstream_rank=base_rank,
                downstream_rank=base_rank + 2,
            )
        else:
            # Stage 3: Aggregator (Matcher -> Aggregator -> Manager)
            run_aggregator_stage(comm, manager_rank=0, upstream_rank=base_rank + 1)


# ---------------------------------------------------------------------------
# Argument Parsing and Entry Point
# ---------------------------------------------------------------------------

def parse_arguments():
    """
    Parse required command-line flags using argparse.

    The specification's flag table writes the flags with one dash (-seq,
    -motifs, -pattern), while its example command uses two dashes (--seq,
    --motifs, --pattern), so both spellings are accepted.
    """
    parser = argparse.ArgumentParser(
        description="MPI-Based Parallel Genome Analysis Algorithm"
    )
    parser.add_argument(
        "--seq",
        "-seq",
        dest="seq",
        required=True,
        help="Path to the DNA sequences file (sequences.txt)",
    )
    parser.add_argument(
        "--motifs",
        "-motifs",
        dest="motifs",
        required=True,
        help="Path to the target motifs file (motifs.txt)",
    )
    parser.add_argument(
        "--pattern",
        "-pattern",
        dest="pattern",
        required=True,
        type=int,
        choices=[1, 2, 3],
        help="MPI communication pattern number (1, 2, or 3)",
    )
    return parser.parse_args()


def validate_process_count(pattern, size, rank):
    """
    Verify that the MPI process count (-n) satisfies the requirements for the
    selected communication pattern.

    Returns:
        bool: True if valid, False otherwise.
    """
    if pattern == 1 and size < 3:
        if rank == 0:
            print(
                f"Error: Pattern #1 requires at least 3 processes (1 manager + >=2 workers), got {size}.",
                file=sys.stderr,
            )
        return False

    if pattern == 2 and size != 4:
        if rank == 0:
            print(
                f"Error: Pattern #2 requires exactly 4 processes (1 manager + 3 pipeline workers), got {size}.",
                file=sys.stderr,
            )
        return False

    if pattern == 3 and ((size - 1) % 3 != 0 or (size - 1) // 3 < 2):
        if rank == 0:
            print(
                f"Error: Pattern #3 requires 1 + 3i processes with i >= 2 (e.g., 7, 10, 13), got {size}.",
                file=sys.stderr,
            )
        return False

    return True


def main():
    """Initialize MPI communicator, validate process count, and run chosen pattern."""
    args = parse_arguments()

    # Query this process's MPI rank and total communicator size (-n).
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()
    size = comm.Get_size()

    # Exit cleanly across all ranks if the process count violates pattern rules.
    if not validate_process_count(args.pattern, size, rank):
        sys.exit(1)

    # Dispatch execution to the requested MPI communication topology.
    if args.pattern == 1:
        run_pattern_1(comm, rank, size, args.seq, args.motifs)
    elif args.pattern == 2:
        run_pattern_2(comm, rank, args.seq, args.motifs)
    elif args.pattern == 3:
        run_pattern_3(comm, rank, size, args.seq, args.motifs)


if __name__ == "__main__":
    main()
