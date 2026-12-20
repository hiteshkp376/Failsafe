# AVISHKAAR submission: FailSafe Signal (TECH BALLERS, Chennai Institute of Technology)

Submission format (from submission_process.docx): abstract under 2 pages in Times New Roman (24 pt title, 14 pt section titles, 11 pt body), plus a video of at most 1 minute uploaded to YouTube. Video needs team intro, problem and motivation, solution and implementation plan, top 3 novel features, and impact.

## Abstract text


# Problem Description

Indian cities are fitting adaptive signals to their busiest junctions. Bengaluru runs [<u>169</u>](https://indianinfrastructure.com/2026/04/06/smart-mobility-a-case-study-of-the-bengaluru-adaptive-traffic-control-system/), Pune [<u>125</u>](https://www.punekarnews.in/?p=214811), Chennai is building [<u>165</u>](https://assamtribune.com/national/ai-powered-adaptive-traffic-signals-will-be-installed-at-165-intersections-in-chennai-1587332), and Delhi, where all 1,529 signals still run on fixed timers, [<u>approved</u>](https://newsable.asianetnews.com/india/delhi-gets-rs-1-789-crore-tech-led-intelligent-traffic-management-articleshow-sy6zzfo) a ₹1,789.52 crore plan for 1,092 adaptive locations on 30 September 2026. Yet the bad days are exactly when these systems get switched off.

**Rain and power cuts.** In June 2026 Cyberabad police [<u>switched off automatic signals</u>](https://telanganatoday.com/cyberabad-police-switch-off-signals-amid-rain-induced-traffic-gridlock) during a downpour. Pune's system has seen [<u>repeated shutdowns</u>](https://www.thebridgechronicle.com/amp/story/news/pune-smart-traffic-signals-face-glitches-contractor-asked-for-report), with the contractor blaming power and the city disputing it.

**VIP and ambulance movement.** VIP convoys take [<u>16 Hyderabad junctions</u>](https://www.deccanchronicle.com/amp/southern-states/telangana/unending-wait-at-signals-frustrate-commuters-1896348) off automatic control. In Bengaluru, Trinity's smart signals [<u>reportedly cannot detect</u>](https://deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Fcongested-junctions-see-round-the-clock-traffic-despite-ai-signals-3224971) unplanned VIP or ambulance movement and run only from midnight to 6 am.

**Peak-hour queues.** A senior Bengaluru traffic official said the AI signals [<u>failed at peak hours</u>](https://deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Fcongested-junctions-see-round-the-clock-traffic-despite-ai-signals-3224971).

**Cost and coverage.** Reported project costs work out to about ₹10 lakh to over ₹1 crore per junction (our division of reported totals), and about [<u>900 Bengaluru junctions</u>](https://deccanherald.com/india/karnataka/bengaluru/smart-signals-ai-takes-over-41-junctionsin-bengaluru-3187050) are still managed manually, with no signal system.

# Problem Validation

We reviewed adaptive-signal deployments in about 20 Indian cities, recent hackathons and published research. Three findings stand out. First, the failures above come from press reports and official statements, not from our assumptions. Second, we found no published rain-performance data for any Indian adaptive system, and most reported gains, such as about 20% less congestion at 75 Bengaluru junctions, come from the agencies themselves. Third, demand for a cheaper, tougher design is stated openly: Kerala's startup mission [<u>invited</u>](https://gm.startupmission.in/eoi/x3RAYDdG3eGKjAYYwb6) a low-cost adaptive controller in 2023, and the largest recent hackathon on the topic ([<u>Gridlock 2.0</u>](https://theprint.in/feature/33000-participants-1100-prototypes-3-ai-solutions-take-on-bengalurus-traffic/3033685/), 33,600 participants) rewarded congestion forecasting, parking and police deployment, not signal hardware. IIT Madras lists [<u>oversaturated junctions</u>](https://tech-talk.iitm.ac.in/traffic-un-jammed) as future work. Planned next step: interviews with traffic police and a junction survey to measure how often signals go manual.

# Existing Solutions and Their Limitations

**C-DAC CoSiCoSt with camera detectors** (Bengaluru, Hyderabad, Pune) is built for lane-less traffic, but leans on cameras, and Bengaluru's cameras have [<u>failed to read plates</u>](https://www.deccanherald.com/city/driver-jumps-signal-car-auto-707470.html) in heavy rain and at night. **Google Project Green Light** suggests timing changes to engineers and does not control signals live. **ITACA** (Mumbai, since 2008) and the [<u>SCATS pilot</u>](https://indiaseatradenews.com/?p=131318) (five intersections, April 2026) are detector-based, centrally managed imports, with localisation still planned for SCATS. **Hackathon and research prototypes** mostly pair camera vehicle detection with emergency-vehicle priority. Common limits: a single sensing mode, VIP handled by manual override, queue exits not sensed, and a high price per junction.

# Our Solution and Its Uniqueness

FailSafe Signal is a junction controller designed around failure, not a sunny day. It combines (1) radar plus camera sensing with a confidence score for every lane, (2) a fallback ladder that steps down from adaptive to fixed-time to flashing, (3) battery and solar backup that sheds AI load before safety logic, (4) a low-cost queue-tail sensor with an exit-blocked check, so green is not wasted on a blocked exit, and (5) VIP and ambulance priority that pre-clears queues along the route and returns to adaptive control on its own. Existing systems add intelligence to the signal; we add resilience. We did not find this combination, with a health log that shows which part failed, in any Indian deployment or hackathon entry we reviewed. Our target is under ₹10 lakh per junction (a design goal, not a quote).

# Technical Description and Feasibility

**Sensing.** A 77 GHz mmWave radar (TI IWR/AWR family) mounted high over each approach tracks vehicle position and speed at night and in light rain. Its range [<u>falls in very heavy rain</u>](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10551492), which is why it is paired with a camera that classifies Indian vehicle types using models trained on IISc's open [<u>UVH-26</u>](https://www.iisc.ac.in/events/aim-iisc-announces-public-release-of-uvh-26-dataset-and-vision-models-for-indian-urban-traffic/) dataset. Target-level fusion scores each lane: when the camera is blinded, radar drives timing; when radar weakens, the camera and queue-tail sensor take over.

**Compute and safety.** A Jetson Orin Nano Super (about 15 W) runs detection and the timing optimiser. A separate STM32 safe controller enforces minimum green, clearance and conflict rules, is the only unit that switches lamps, and drops to flashing if its watchdog trips.

**Power.** A 300 mm LED head draws roughly 15 to 17 W; a 12 V 40 Ah LiFePO4 battery gives about 384 Wh usable, and three power modes shed AI load first (our estimate: about 75, 55 and 26 W).

**VIP route.** An authorised web app plans the route and sends signed, logged requests to the junctions ahead. Siren detection by microphone (500 to 2,000 Hz) is an assist only, never the sole trigger.

**Feasibility.** We will test in the SUMO simulator against a fixed-time baseline under rain, blind-camera, power-cut and convoy scenarios, then on a scaled four-way junction. Prototype parts are about ₹65,000 to ₹95,000 plus one radar evaluation board (\$175 to \$437); these are estimates and prices will be re-checked. Success measures: average delay, maximum queue, time spent in each fallback state, recovery time after a convoy, and zero conflicting greens.

# Prototype Plan and Flowchart

Build order: SUMO baseline, scaled junction, fallback ladder, VIP planner simulation, then the siren add-on.

*(Figure 1, the flowchart image, is in the original submission document and is not in this repo yet.)*

**Figure 1.** Radar and camera feed a per-lane confidence score; the fallback ladder steps down safely; only the safe controller drives the lamps.

## 1-minute video script (138 words, about 55 s plus names)

- 0-6 s, team: Hi, we're TECH BALLERS from Chennai Institute of Technology: [Name], [Name], [Name] and [Name].
- beat 2: Indian cities are putting AI on traffic signals, but when it rains, the power cuts or a VIP convoy arrives, officers switch them off. Cyberabad police did exactly that in June.
- beat 3: Our answer is FailSafe Signal, a low-cost adaptive controller built for the bad day. We prove it in simulation, then on a scaled junction.
- beat 4: Three novel features. One: radar plus camera fusion with a fallback ladder, so a blinded camera never means a blind junction. Two: a power-cut mode that sheds AI first and safety last. Three: VIP and ambulance priority that clears the road ahead, then hands control back on its own.
- beat 5: The impact: fewer jams, faster ambulances, less idling pollution, and signals cities can afford and trust. FailSafe Signal. Thank you.

Open items: member names for the video; the submission doc gives no deadline or portal link.
