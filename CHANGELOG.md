# Changelog

## [0.12.0](https://github.com/ffxi-dev/agent-skills/compare/v0.11.0...v0.12.0) (2027-01-02)


### Features

* **scholar:** name the mob stat tables and their freshness flags ([#21](https://github.com/ffxi-dev/agent-skills/issues/21)) ([fa4b103](https://github.com/ffxi-dev/agent-skills/commit/fa4b10371825957341ba1585bf5bf3be32164dda))

## [0.11.0](https://github.com/ffxi-dev/agent-skills/compare/v0.10.0...v0.11.0) (2026-12-31)


### Features

* **scholar:** name the new MCP tools, the counting rules, and the catalog's functions ([#20](https://github.com/ffxi-dev/agent-skills/issues/20)) ([2c8c044](https://github.com/ffxi-dev/agent-skills/commit/2c8c04491f200e61463b88a2fa9d2bede3cea20f))


### Bug Fixes

* **scholar:** name the SQL traps agents hit in the query log ([#18](https://github.com/ffxi-dev/agent-skills/issues/18)) ([5abc75b](https://github.com/ffxi-dev/agent-skills/commit/5abc75bf7bb42b6019563b14e34c0186d01dd3d8))

## [0.10.0](https://github.com/ffxi-dev/agent-skills/compare/v0.9.1...v0.10.0) (2026-12-20)


### Features

* mogsafe-upload sends a capture to Mogsafe over tus, resumably ([#17](https://github.com/ffxi-dev/agent-skills/issues/17)) ([2862e91](https://github.com/ffxi-dev/agent-skills/commit/2862e919cd87e3e323418507f64b9b2ab6b849e8))


### Bug Fixes

* **scholar:** give replay_url beside lens_url with any packet claim ([#15](https://github.com/ffxi-dev/agent-skills/issues/15)) ([9bb75a6](https://github.com/ffxi-dev/agent-skills/commit/9bb75a6e7af8824311fbdbdd8477491541dd1ddf))

## [0.9.1](https://github.com/ffxi-dev/agent-skills/compare/v0.9.0...v0.9.1) (2026-12-01)


### Bug Fixes

* **scholar:** pin ffxi-dev/packets v2.4.0 and point at captures.download_url ([#13](https://github.com/ffxi-dev/agent-skills/issues/13)) ([069f68e](https://github.com/ffxi-dev/agent-skills/commit/069f68e405ad4b715be084c240b7e5f2cd1b3fe7))

## [0.9.0](https://github.com/ffxi-dev/agent-skills/compare/v0.8.0...v0.9.0) (2026-11-27)


### Features

* scholar reads any Mogsafe link: page data, SQL for MCP, and the .xicap itself ([#11](https://github.com/ffxi-dev/agent-skills/issues/11)) ([d93fdcc](https://github.com/ffxi-dev/agent-skills/commit/d93fdcc54e2be07417c20df0f1de4c3b23cdd643))

## [0.8.0](https://github.com/ffxi-dev/agent-skills/compare/v0.7.0...v0.8.0) (2026-11-01)


### Features

* add scholar skill, which asks SQL across every capture Vault archives ([aba6039](https://github.com/ffxi-dev/agent-skills/commit/aba60396b5334092f88007591294221e45c9b94a))

## [0.7.0](https://github.com/ffxi-dev/agent-skills/compare/v0.6.0...v0.7.0) (2026-10-30)


### Features

* lsb-pr-review flags mismatched units in time arithmetic ([e56dbca](https://github.com/ffxi-dev/agent-skills/commit/e56dbca204bfb5ee14995e50f8d0554675e9144c))


### Bug Fixes

* hook uses python when python3 is absent, and propagates exit 2 on Windows ([248086e](https://github.com/ffxi-dev/agent-skills/commit/248086ee35e242942463da8bd39c5dca4c1e55e8))

## [0.6.0](https://github.com/sruon/lsb-agents-skills/compare/v0.5.0...v0.6.0) (2026-08-26)


### Features

* add ffxi-packets skill ([1ab8492](https://github.com/sruon/lsb-agents-skills/commit/1ab8492e6af05a24520cf23dac715cce06be54a6))
* add ffxi-re skill ([933ea04](https://github.com/sruon/lsb-agents-skills/commit/933ea04b60c483515214597e1323eb6810dfc36b))
* add ffxi-resources skill ([1564ae3](https://github.com/sruon/lsb-agents-skills/commit/1564ae342c0f9f14977e61c7bc26331aad725bed))
* add lsb-build skill ([127e1f1](https://github.com/sruon/lsb-agents-skills/commit/127e1f1ea807af5ec940722f8e40b800e474925c))
* add lsb-exploit skill ([5846b65](https://github.com/sruon/lsb-agents-skills/commit/5846b6558d5118383a5115323999045893b98bb5))
* add lsb-profile skill ([5c506d1](https://github.com/sruon/lsb-agents-skills/commit/5c506d1bff359f701e37f07abdf062c5bfe895ca))
* add lsb-tests skill ([a5c4276](https://github.com/sruon/lsb-agents-skills/commit/a5c4276dfea2af121eab08163582bb86c6e279cc))
* add sanitizer build types and --tracy to lsb-build ([8727596](https://github.com/sruon/lsb-agents-skills/commit/8727596052cedee6f51c90b17969199198cbf3ad))


### Bug Fixes

* correct inaccurate claims across skills found in audit ([c934c7c](https://github.com/sruon/lsb-agents-skills/commit/c934c7c8c37c8eb2d63c8f90f229355e933720c5))
* drop author-specific home-directory fallback paths from skill scripts ([47263d1](https://github.com/sruon/lsb-agents-skills/commit/47263d15c081cb3ab553d8faea1b27c76334eae7))
* ffxi-wiki crashes on Japanese output and misses FFO pages by English name ([858dfab](https://github.com/sruon/lsb-agents-skills/commit/858dfab8f887d87726d673303b751fcd739f8b1c))
* gitignore the ffxi-resources corpus (missed in its commit) ([92b300c](https://github.com/sruon/lsb-agents-skills/commit/92b300c447561568eabb2b39b746f3b40824e283))
