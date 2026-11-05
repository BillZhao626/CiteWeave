# ADR 0131: Bounded local output and runtime capacity

Status: Accepted for local Development; no release qualification.

The saved Polar Agent run exhausted its 2048 output tokens before producing a
Final. The Owner permits bounded increases within the existing local grant.
This differs from the RAN1 identity failures, whose completed outputs were not
truncated and do not justify increasing their output cap.

Local manifests may explicitly reserve up to 8192 output tokens, 1800 seconds
per phase, and 7200 seconds per run. Defaults remain 120/480 seconds; existing
manifest bytes and historical identities remain unchanged. Agent output
profiles expose 4096/6144/8192 without changing evidence read bounds, decision
or tool counts. Normal and Agent take the declared run deadline, bounded by
grant expiry. The actual local chat template/tokenizer still rejects a request
unless its input plus full output reservation fits the actual model context.

The first new Polar experiment reserves 4096 output tokens in a 12288-token
model context. Its phase timeout is based on the observed 14B decoding latency;
actual memory, timing, completion, necessary evidence and semantics are assessed
separately. A larger cap is neither answer quality nor permission for retries.

Alternatives: retain 2048 (known truncation), or unbounded output/time (rejected).
No durable schema changes or data migration are required. No paid scope,
authority ceiling, UNKNOWN replay rule or publication validation is changed.

Follow-up: the actual Agent search timed out at its inherited 8-second tool
limit. An exact, zero-provider replay took 10.8 seconds on the CPU gateway and
returned nine physically valid atoms, with explicit reranker degradation. Local
manifests may therefore declare a tool timeout of 1..120 seconds (default 8),
included in the Agent configuration identity. The first correction selects 45.
Inner source/model bounds, ranking, scopes and tool counts are unchanged; this
replay does not establish autonomous evidence acquisition or semantic quality.

The first public-RFC rebuild on the same CPU gateway failed during indexing
with GatewayError after25.6 seconds; the attempt and partial private index are
retained. Gateway reads may explicitly use1..120 seconds (default15), structural
retrieval1..120 (default25), and BGE1..90 (default10). The CPU follow-up selects
60/120/45 respectively. TLS verification, connect limits, absolute stage/Run
deadlines, bounded attempts, ranking and token/scope checks stay unchanged.

The actual frozen RFC attempts exposed an additional old10-second navigation
BGE bound (normal structural retrieval already used the new setting). Actual
zero-LLM CPU replay took10.3/11.7/11.6 seconds for its three batches and36.1 seconds
overall. Navigation now consumes the same explicit retrieval/BGE timeout fields,
with default25/10 unchanged. It selects no extra evidence or different ranking.

The first exact selected-route replay then proved that the derived-unit branch
had a second independent10-second BGE guard. It now uses the same explicit BGE
setting as the classic path. A simulated11-second call verifies the selected
45-second allowance and rejection at both the default10-second and a shorter
outer deadline. The failed replay remains retained; a new replay is required
before any fresh paid regression.

The second exact selected-route replay completed two batches in14.4/18.2s,
then exhausted the shared45s allowance during batch three. The owned CPU
configuration therefore selects90s for the complete bounded BGE stage, still
inside the120s retrieval deadline and with60s per HTTP read. Defaults and
maximum schema bounds are unchanged. Both failed replays remain retained.
