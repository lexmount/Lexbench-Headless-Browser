# Five-engine L3 results

Run `l3_public_smoke`, 240 attempts.

## L3 frozen interactive environments

Unit: episode. k=3. Chrome must pass 3/3 on every bound driver; a miss is a task defect.
L3-a covers Apps, MiniWoB and WebShop. L3-b requires replay receipts, native steps and the terminal URL.
Incomplete triples, infrastructure faults and unavailable replay profiles are excluded. Performance is diagnostic.

| Lane | Engine | Observed 3/3 | Observed rate | Excluded triples | Scored 3/3 |
|---|---|---:|---:|---:|---:|
| L3-a | chrome | 12/12 | 100.00% | 0 | N/A |
| L3-a | moli | 8/12 | 66.67% | 0 | 8/12 |
| L3-a | lightpanda | 8/12 | 66.67% | 0 | 8/12 |
| L3-a | obscura | 5/12 | 41.67% | 0 | 5/12 |
| L3-a | kitesurf | 5/12 | 41.67% | 0 | 5/12 |
| L3-b | chrome | 4/4 | 100.00% | 0 | N/A |
| L3-b | moli | 3/4 | 75.00% | 0 | 3/4 |
| L3-b | lightpanda | 1/4 | 25.00% | 0 | 1/4 |
| L3-b | obscura | N/A | N/A | 4 | N/A |
| L3-b | kitesurf | N/A | N/A | 4 | N/A |

### Results by subset and driver

| subset | driver | engine | observed attempts passed | observed pass rate | observed episodes 3/3 | observed pass^3 | scored episodes | scored pass rate | scored pass^3 | infra / missing | oracle wall median ms | step median ms | attempt median ms | harness overhead median ms | peak PSS median MiB | memory curves | crash rate | reward divergences |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| l3.apps | agent_browser | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 1032.4 | 153.0 | 1465.0 | 432.6 | 253.1 | 3 | 0.00% | 0 |
| l3.apps | agent_browser | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 1100.7 | 153.7 | 1555.0 | 454.3 | 36.2 | 3 | 0.00% | 0 |
| l3.apps | agent_browser | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 688.6 | 111.9 | 1090.0 | 386.4 | 20.0 | 3 | 0.00% | 0 |
| l3.apps | agent_browser | obscura | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 863.5 | 127.3 | 1295.0 | 442.9 | 52.7 | 3 | 0.00% | 0 |
| l3.apps | agent_browser | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8024.2 | 8009.8 | 10312.0 | 2287.8 | 422.7 | 3 | 0.00% | 0 |
| l3.apps | cdp_use | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 858.0 | 101.7 | 1707.0 | 969.0 | 365.5 | 3 | 0.00% | 0 |
| l3.apps | cdp_use | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 738.7 | 93.1 | 1835.0 | 1061.0 | 42.6 | 3 | 0.00% | 0 |
| l3.apps | cdp_use | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 95.7 | 16.3 | 2310.0 | 2198.1 | 13.0 | 3 | 0.00% | 0 |
| l3.apps | cdp_use | obscura | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 553.2 | 86.2 | 1445.0 | 891.8 | 27.7 | 3 | 0.00% | 0 |
| l3.apps | cdp_use | kitesurf | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 2056.6 | 114.7 | 2861.0 | 804.4 | 426.3 | 3 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 5259.4 | 698.0 | 7501.0 | 2211.3 | 271.8 | 3 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 4848.6 | 709.9 | 7106.0 | 2257.4 | 82.3 | 3 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 4482.9 | 683.6 | 6962.0 | 2479.1 | 28.7 | 3 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | obscura | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 4589.2 | 691.4 | 6844.0 | 2254.8 | 54.0 | 3 | 0.00% | 0 |
| l3.apps | chrome_devtools_mcp | kitesurf | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 5647.5 | 712.5 | 9047.0 | 3410.0 | 460.8 | 3 | 0.00% | 0 |
| l3.apps | playwright | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 1767.0 | 246.7 | 3139.0 | 1380.3 | 269.0 | 3 | 0.00% | 0 |
| l3.apps | playwright | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 2362.2 | 370.4 | 3487.0 | 1075.8 | 43.9 | 3 | 0.00% | 0 |
| l3.apps | playwright | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 1117.9 | 161.0 | 2510.0 | 1218.8 | 35.6 | 3 | 0.00% | 0 |
| l3.apps | playwright | obscura | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 1797.9 | 285.5 | 3160.0 | 1336.1 | 34.7 | 3 | 0.00% | 0 |
| l3.apps | playwright | kitesurf | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 3438.1 | 449.7 | 4835.0 | 1417.9 | 436.5 | 3 | 0.00% | 0 |
| l3.miniwob | agent_browser | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 955.1 | 197.2 | 1371.0 | 415.9 | 325.7 | 3 | 0.00% | 0 |
| l3.miniwob | agent_browser | moli | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8955.7 | 303.5 | 10876.0 | 1968.2 | 47.1 | 3 | 0.00% | 0 |
| l3.miniwob | agent_browser | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 625.8 | 139.8 | 1073.0 | 466.5 | 29.3 | 3 | 0.00% | 0 |
| l3.miniwob | agent_browser | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 1052.9 | 216.7 | 2918.0 | 1842.7 | 70.8 | 3 | 0.00% | 0 |
| l3.miniwob | agent_browser | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8022.6 | 8010.3 | 10523.0 | 2500.0 | 441.2 | 3 | 0.00% | 0 |
| l3.miniwob | cdp_use | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 818.6 | 124.6 | 1586.0 | 767.4 | 297.8 | 3 | 0.00% | 0 |
| l3.miniwob | cdp_use | moli | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8910.4 | 206.5 | 11118.0 | 2207.6 | 53.7 | 3 | 0.00% | 0 |
| l3.miniwob | cdp_use | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 149.7 | 27.1 | 2464.0 | 2245.7 | 30.0 | 3 | 0.00% | 0 |
| l3.miniwob | cdp_use | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8755.8 | 191.9 | 11059.0 | 2370.8 | 64.4 | 3 | 0.00% | 0 |
| l3.miniwob | cdp_use | kitesurf | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 2899.4 | 230.7 | 3677.0 | 891.3 | 538.1 | 3 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 2971.5 | 732.5 | 5072.0 | 2100.5 | 429.7 | 3 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | moli | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 10348.5 | 818.5 | 14109.0 | 3584.5 | 65.5 | 3 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 10498.1 | 737.2 | 12936.0 | 2437.9 | 48.4 | 3 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8419.9 | 8001.3 | 12642.0 | 4222.1 | 45.8 | 3 | 0.00% | 0 |
| l3.miniwob | chrome_devtools_mcp | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 7417.2 | 5546.7 | 11964.0 | 4546.8 | 442.7 | 3 | 0.00% | 0 |
| l3.miniwob | playwright | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 1545.8 | 290.0 | 2950.0 | 1348.3 | 311.4 | 3 | 0.00% | 0 |
| l3.miniwob | playwright | moli | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 9670.3 | 777.5 | 12348.0 | 2541.1 | 65.5 | 3 | 0.00% | 0 |
| l3.miniwob | playwright | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 859.3 | 166.3 | 1997.0 | 1137.7 | 28.8 | 3 | 0.00% | 0 |
| l3.miniwob | playwright | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 9430.8 | 619.4 | 12244.0 | 2813.2 | 54.6 | 3 | 0.00% | 0 |
| l3.miniwob | playwright | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 9218.6 | 8035.8 | 11981.0 | 2674.4 | 431.0 | 3 | 0.00% | 0 |
| l3.real_replay | agent_browser | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 735.8 | 187.6 | 1166.0 | 443.4 | 282.5 | 3 | 0.00% | 0 |
| l3.real_replay | agent_browser | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 907.3 | 269.8 | 1427.0 | 447.5 | 47.4 | 3 | 0.00% | 0 |
| l3.real_replay | agent_browser | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 15026.2 | 15009.1 | 16922.0 | 1895.8 | 14.1 | 3 | 0.00% | 0 |
| l3.real_replay | agent_browser | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 1.0 | — | 17.1 | 3 | 0.00% | 0 |
| l3.real_replay | agent_browser | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 6.0 | — | 372.2 | 3 | 0.00% | 0 |
| l3.real_replay | cdp_use | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 556.9 | 123.6 | 1516.0 | 997.5 | 318.2 | 3 | 0.00% | 0 |
| l3.real_replay | cdp_use | moli | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 15346.5 | 15010.4 | 17826.0 | 2467.1 | 72.9 | 3 | 0.00% | 0 |
| l3.real_replay | cdp_use | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 15033.6 | 15001.1 | 17531.0 | 2497.4 | 13.7 | 3 | 0.00% | 0 |
| l3.real_replay | cdp_use | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 2.0 | — | 27.7 | 3 | 0.00% | 0 |
| l3.real_replay | cdp_use | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 4.0 | — | 396.3 | 3 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 1996.6 | 64.3 | 4220.0 | 2223.4 | 352.0 | 3 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 2296.7 | 165.1 | 4501.0 | 2262.1 | 43.2 | 3 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 15186.1 | 15001.4 | 19156.0 | 3992.4 | 14.7 | 3 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 9.0 | — | 17.7 | 3 | 0.00% | 0 |
| l3.real_replay | chrome_devtools_mcp | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 9.0 | — | 369.0 | 3 | 0.00% | 0 |
| l3.real_replay | playwright | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 934.3 | 103.0 | 2551.0 | 1616.7 | 415.3 | 3 | 0.00% | 0 |
| l3.real_replay | playwright | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 2194.7 | 398.3 | 3769.0 | 1565.2 | 66.2 | 3 | 0.00% | 0 |
| l3.real_replay | playwright | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 696.8 | 111.2 | 2134.0 | 1400.4 | 22.9 | 3 | 0.00% | 0 |
| l3.real_replay | playwright | obscura | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 11.0 | — | 27.5 | 3 | 0.00% | 0 |
| l3.real_replay | playwright | kitesurf | 0/0 | — | 0/0 | — | 0 | — | — | 3 / 0 | — | — | 2.0 | — | 396.6 | 3 | 0.00% | 0 |
| l3.webshop | agent_browser | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 7822.2 | 274.6 | 8181.0 | 388.5 | 377.4 | 3 | 0.00% | 0 |
| l3.webshop | agent_browser | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 9353.7 | 310.0 | 9781.0 | 367.0 | 61.5 | 3 | 0.00% | 0 |
| l3.webshop | agent_browser | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 4072.4 | 143.2 | 4515.0 | 442.6 | 27.1 | 3 | 0.00% | 0 |
| l3.webshop | agent_browser | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8213.2 | 4090.1 | 10039.0 | 1825.8 | 50.4 | 3 | 0.00% | 0 |
| l3.webshop | agent_browser | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8023.4 | 8007.8 | 10342.0 | 2315.0 | 442.7 | 3 | 0.00% | 0 |
| l3.webshop | cdp_use | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 6343.6 | 220.0 | 7219.0 | 909.9 | 372.2 | 3 | 0.00% | 0 |
| l3.webshop | cdp_use | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 7101.7 | 241.8 | 7838.0 | 1005.1 | 57.5 | 3 | 0.00% | 0 |
| l3.webshop | cdp_use | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 35.0 | 11.9 | 2552.0 | 2507.8 | 14.7 | 3 | 0.00% | 0 |
| l3.webshop | cdp_use | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8170.2 | 4055.3 | 10577.0 | 2392.2 | 29.0 | 3 | 0.00% | 0 |
| l3.webshop | cdp_use | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 11775.4 | 571.6 | 14127.0 | 2339.6 | 516.1 | 3 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 32107.5 | 1240.2 | 34505.0 | 2384.3 | 359.0 | 3 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 22401.0 | 763.0 | 24694.0 | 2293.0 | 67.9 | 3 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | lightpanda | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8866.2 | 4359.5 | 12747.0 | 3878.1 | 26.3 | 3 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | obscura | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 8941.5 | 4356.7 | 12851.0 | 3916.0 | 54.0 | 3 | 0.00% | 0 |
| l3.webshop | chrome_devtools_mcp | kitesurf | 0/3 | 0.00% | 0/1 | 0.00% | 1 | 0.00% | 0.00% | 0 / 0 | 9961.3 | 4379.8 | 14875.0 | 4932.8 | 510.9 | 3 | 0.00% | 0 |
| l3.webshop | playwright | chrome | 3/3 | 100.00% | 1/1 | 100.00% | 0 | — | — | 0 / 0 | 11894.7 | 419.5 | 13294.0 | 1232.9 | 334.4 | 3 | 0.00% | 0 |
| l3.webshop | playwright | moli | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 21107.1 | 734.2 | 22174.0 | 1123.8 | 85.1 | 3 | 0.00% | 0 |
| l3.webshop | playwright | lightpanda | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 9260.3 | 329.5 | 10441.0 | 1332.8 | 43.8 | 3 | 0.00% | 0 |
| l3.webshop | playwright | obscura | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 16466.5 | 584.3 | 17530.0 | 1202.4 | 54.1 | 3 | 0.00% | 0 |
| l3.webshop | playwright | kitesurf | 3/3 | 100.00% | 1/1 | 100.00% | 1 | 100.00% | 100.00% | 0 / 0 | 47474.3 | 1647.5 | 48720.0 | 1245.7 | 589.1 | 3 | 0.00% | 0 |

Oracle wall time covers native navigation and DSL execution. Attempt time also includes adapter/binding/grading work.
Memory curves and peak PSS are unscored, concurrent diagnostics; no calibrated resource comparison is claimed.

### L3 failure class and origin

| subset | engine | driver | failure class | origin | attempts |
|---|---|---|---|---|---:|
| l3.apps | kitesurf | agent_browser | timeout | l3_oracle | 3 |
| l3.apps | lightpanda | cdp_use | engine_unsupported | l3_oracle | 3 |
| l3.miniwob | moli | agent_browser | timeout | l3_oracle | 3 |
| l3.miniwob | obscura | agent_browser | cdp_semantic | l3_oracle | 3 |
| l3.miniwob | kitesurf | agent_browser | timeout | l3_oracle | 3 |
| l3.miniwob | moli | cdp_use | timeout | l3_oracle | 3 |
| l3.miniwob | lightpanda | cdp_use | engine_unsupported | l3_oracle | 3 |
| l3.miniwob | obscura | cdp_use | timeout | l3_oracle | 3 |
| l3.miniwob | moli | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.miniwob | obscura | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.miniwob | kitesurf | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.miniwob | moli | playwright | timeout | l3_oracle | 3 |
| l3.miniwob | obscura | playwright | timeout | l3_oracle | 3 |
| l3.miniwob | kitesurf | playwright | timeout | l3_oracle | 3 |
| l3.real_replay | lightpanda | agent_browser | timeout | l3_oracle | 3 |
| l3.real_replay | obscura | agent_browser | infra | l3_replay_transport | 3 |
| l3.real_replay | kitesurf | agent_browser | infra | l3_replay_transport | 3 |
| l3.real_replay | moli | cdp_use | timeout | l3_oracle | 3 |
| l3.real_replay | lightpanda | cdp_use | timeout | l3_oracle | 3 |
| l3.real_replay | obscura | cdp_use | infra | l3_replay_transport | 3 |
| l3.real_replay | kitesurf | cdp_use | infra | l3_replay_transport | 3 |
| l3.real_replay | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.real_replay | obscura | chrome_devtools_mcp | infra | l3_replay_transport | 3 |
| l3.real_replay | kitesurf | chrome_devtools_mcp | infra | l3_replay_transport | 3 |
| l3.real_replay | obscura | playwright | infra | l3_replay_transport | 3 |
| l3.real_replay | kitesurf | playwright | infra | l3_replay_transport | 3 |
| l3.webshop | obscura | agent_browser | timeout | l3_oracle | 3 |
| l3.webshop | kitesurf | agent_browser | timeout | l3_oracle | 3 |
| l3.webshop | lightpanda | cdp_use | engine_unsupported | l3_oracle | 3 |
| l3.webshop | obscura | cdp_use | timeout | l3_oracle | 3 |
| l3.webshop | kitesurf | cdp_use | timeout | l3_oracle | 3 |
| l3.webshop | lightpanda | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.webshop | obscura | chrome_devtools_mcp | timeout | l3_oracle | 3 |
| l3.webshop | kitesurf | chrome_devtools_mcp | timeout | l3_oracle | 3 |

### L3 Chrome qualification

- `apps_demo_checkout`: pass
- `miniwob_click_tab_2_01`: pass
- `rr_quotes_pagination`: pass
- `webshop_001`: pass
