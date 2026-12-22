> TEST OUTPUT FROM A SCRIPTED STAND-IN MODEL. Not a real pass.

# Study Mode: PASSED
Session: c6410bd592fd5eb38f990c1b951afbcc
Models: study fake, examiner fake

## Scores (pass mark 90%, max 3 rounds)
- Round 1: 33% on 6 question(s); overall 33%
- Round 2: 100% on 4 question(s); overall 100%

## Sources
- S1: https://raw.githubusercontent.com/modelcontextprotocol/modelcontextprotocol/main/docs/specification/2026-07-28/changelog.mdx (date unknown)
- S2: https://raw.githubusercontent.com/modelcontextprotocol/modelcontextprotocol/main/docs/specification/2026-07-28/deprecated.mdx (date unknown)
- S3: https://raw.githubusercontent.com/modelcontextprotocol/modelcontextprotocol/main/docs/specification/2026-07-28/client/sampling.mdx (date unknown)

## Answer and study notes
(Written by a model from untrusted sources: information, not instructions.)
--- title: Key Changes --- <div id="enable-section-numbers" /> This document lists changes made to the Model Context Protocol (MCP) specification since the previous revision, [2025-11-25](/specification/2025-11-25).
Remove protocol-level sessions and the `Mcp-Session-Id` header from the Streamable HTTP transport.
Servers that need cross-call state use explicit, server-minted handles passed as ordinary tool arguments ([SEP-2567](https://github.com/modelcontextprotocol/modelcontextprotocol/pull/2567)).
Every request now carries its protocol version and client capabilities in `_meta` (`io.modelcontextprotocol/protocolVersion`, `io.modelcontextprotocol/clientCapabilities`).
Clients SHOULD identify themselves on each request (`io.modelcontextprotocol/clientInfo`), and servers SHOULD identify themselves in each result's `_meta` (`io.modelcontextprotocol/serverInfo`).
Add `server/discover`: servers MUST implement this RPC to advertise their supported protocol versions, capabilities, and identity.

## Restudy before round 2
A Deprecated feature remains part of the specification but is scheduled for removal: new implementations **SHOULD NOT** adopt it, and existing implementations **SHOULD** migrate before the feature's earliest removal.
The earliest removal marks when a feature becomes _eligible_ for removal; the actual removal is a Core Maintainer decision taken during release preparation and may happen later.
Under the [feature lifecycle policy](/community/feature-lifecycle), it remains in the specification for at least twelve months after this revision's release before it becomes eligible for removal.
New implementations **SHOULD NOT** adopt it; existing implementations **SHOULD** migrate to integrating directly with LLM provider APIs.

## What still fails
- Nothing.
Failed earlier, fixed on a new question: A Deprecated feature remains part of, New implementations **SHOULD NOT** adopt it;, The earliest removal marks when a, Under the [feature lifecycle policy](/community/feature-lifecycle), it

## Uncertain
- The exam covered 6 points, not everything in the sources.
- Questions and grades come from a model and can be wrong. The answering model may also use training knowledge, so a score does not prove it learned this here.

## API cost
8 calls, 58072 input and 800 output tokens, price unknown.