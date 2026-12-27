# Synthetic dataset — review sheet

Spot-check each case: are the gold labels what a careful human would extract? Are relative due dates resolved correctly? Is each 'unanswerable' question really unanswered?

## s01 — Sprint 14 planning (text, 584 words, meeting 2026-06-23)

**Decisions**
- Use Stripe Elements SDK for the payment form integration. — owner: Marcus  
  > we are officially deciding that Marcus will own using the Stripe Elements SDK for our payment form integration.
- Implement 1-click checkout only for returning saved-card users in Sprint 14. — owner: Elena  
  > Elena will own implementing 1-click checkout only for returning saved-card users for this sprint.

**Action items**
- Draft the technical design doc for payment routing. — assignee: Marcus, due: 2026-07-03, depends on: None  
  > Marcus will draft the technical design doc for payment routing by next Friday.
- Update the Figma wireframes for the order review screen. — assignee: Elena, due: 2026-07-02, depends on: None  
  > Elena will update the Figma wireframes for the order review screen by July 2nd, 2026.
- Integrate the legacy loyalty points endpoint. — assignee: David, due: None, depends on: Core Backend team's updated API release  
  > David will integrate the legacy loyalty points endpoint once the Core Backend team releases their API update.

**Gaps**
- [high] Unowned QA regression testing deadline. — _A firm deadline of July 6th was set for end-to-end regression testing, but no team member or QA resource was assigned ownership, risking missed testing and delayed release._

**Questions**
- `lookup` Which SDK did the team decide to use for payment form integration?  
  answer: Stripe Elements SDK.  
  > we are officially deciding that Marcus will own using the Stripe Elements SDK for our payment form integration.
- `lookup` What UI design deliverable is expected by July 2nd, 2026?  
  answer: Updated Figma wireframes for the order review screen.  
  > Elena will update the Figma wireframes for the order review screen by July 2nd, 2026.
- `owner` Who owns the decision to restrict 1-click checkout to returning saved-card users for this sprint?  
  answer: Elena.  
  > Elena will own implementing 1-click checkout only for returning saved-card users for this sprint.
- `date` What is the due date for Marcus to complete the technical design doc for payment routing?  
  answer: July 3, 2026.  
  > Marcus will draft the technical design doc for payment routing by next Friday.
- `multi_hop` Which team's API release is blocking David, and what is he waiting to integrate?  
  answer: David is waiting on the Core Backend team's API update so he can integrate the legacy loyalty points endpoint.  
  > David will integrate the legacy loyalty points endpoint once the Core Backend team releases their API update.  
  > The Core Backend team mentioned they might not ship that updated endpoint until early next week, so that blocks me.
- `summary` What were the main decisions and assigned tasks agreed upon during the meeting?  
  answer: The team decided to use the Stripe Elements SDK (owned by Marcus) and limit 1-click checkout to returning saved-card users (owned by Elena). Key tasks include Marcus drafting the technical design doc by July 3rd, Elena updating order review Figma wireframes by July 2nd, and David integrating the loyalty points endpoint once Core Backend releases their API update.
- `unanswerable` What is the total estimated transaction fee percentage for the Stripe gateway integration?  
  answer: None

---

## s02 — Incident review: payment outage (vtt, 1433 words, meeting 2026-07-02)

**Decisions**
- Migrate all internal and external TLS certificate management to Cert-Manager with automated Vault and Let's Encrypt provisioning. — owner: Marcus  
  > We are officially deciding to migrate all certificate management to Cert-Manager with automated provisioning, and Marcus will own that.
- Add synthetic monitoring integration checks in staging and production to check SSL certificate expiration 30 days prior to expiry. — owner: Priya  
  > Let's formally agree to add synthetic monitoring checks for cert expiration 30 days out, with Priya owning the rollout.

**Action items**
- Audit all existing production and staging domain certificates to create a centralized certificate inventory. — assignee: Marcus, due: 2026-07-10, depends on: None  
  > Marcus, please audit all existing production and staging domain certificates by Friday, July 10th.
- Update the incident playbook for manual emergency certificate rotations. — assignee: Elena, due: 2026-07-17, depends on: None  
  > Elena, can you update the incident playbook for manual cert emergency rotations by July 17th?
- Set up real-time PagerDuty alerts for payment gateway health endpoints. — assignee: Sam, due: None, depends on: Marcus completing the certificate audit inventory  
  > Sam, set up the PagerDuty alerts for the payment gateway endpoints once Marcus completes the cert audit.
- Schedule the executive post-mortem review presentation for next month. — assignee: Sarah, due: None, depends on: None  
  > Sarah, please schedule the executive post-mortem review presentation for next month.

**Gaps**
- [high] Secondary on-call engineer lacked IAM admin permissions to resolve production secrets during an off-hours escalation. — _During the outage, the secondary on-call responder (Sam) was paged when the primary engineer fell ill, but could not perform remediation due to missing credentials, causing a 15-minute delay while waking up another engineer. The team did not create an action item or assign ownership to audit secondary on-call access permissions._
- [medium] Critical infrastructure monitoring alert destination channels are unowned and unmonitored following organizational restructuring. — _Datadog triggered an expiration warning 7 days prior to the outage, but it was routed to a Slack channel with zero active members due to an unaddressed post-reorg configuration gap. The team acknowledged the gap in passing but did not assign an owner or deadline to audit and clean up alert routing._

**Questions**
- `lookup` How long did the payment outage last before traffic was restored?  
  answer: 40 minutes (from 8:15 AM UTC to 8:55 AM UTC).  
  > And the outage lasted precisely 40 minutes before traffic was restored at 8:55 AM UTC.
- `lookup` What was the direct root cause of the payment gateway failure?  
  answer: An expired TLS certificate on api.payments.internal prevented the checkout microservice from completing a secure TLS handshake with the payment proxy.  
  > The root cause was an expired TLS certificate on api.payments.internal.
- `owner` Who owns the decision to migrate certificate management to Cert-Manager with automated provisioning?  
  answer: Marcus  
  > We are officially deciding to migrate all certificate management to Cert-Manager with automated provisioning, and Marcus will own that.
- `date` What is the deadline for Marcus to complete the audit of domain certificates?  
  answer: 2026-07-10 (Friday, July 10, 2026).  
  > Marcus, please audit all existing production and staging domain certificates by Friday, July 10th.
- `multi_hop` Why was Sam unable to replace the expired TLS certificate immediately when paged, and who is assigned to update the emergency rotation playbook?  
  answer: Sam lacked admin access credentials to the AWS Secrets Manager production vault where private keys and cert stores were kept, and Elena is assigned to update the emergency playbook.  
  > I identified that the TLS cert expired, but I didn't have admin access credentials to the AWS Secrets Manager production vault.  
  > Elena, can you update the incident playbook for manual cert emergency rotations by July 17th?
- `summary` What were the main decisions agreed upon during the incident post-mortem?  
  answer: The team decided to migrate all internal and external TLS certificate management to Cert-Manager with automated provisioning owned by Marcus, and to add synthetic monitoring integration checks for certificate expiration 30 days prior to expiry owned by Priya.
- `unanswerable` What was the exact dollar value of lost revenue during the 40-minute payment outage?  
  answer: None

---

## s03 — 1:1 manager and engineer (text, 381 words, meeting 2026-07-10)

**Decisions**
- Priya will lead the core billing service database migration project. — owner: Priya  
  > Awesome. So it is settled: Priya will lead the database migration project.

**Action items**
- Draft a detailed migration architecture document. — assignee: Priya, due: 2026-07-31, depends on: None  
  > Sure thing. I can get the architecture document drafted by the end of the month.
- Send a calendar invite to Dave for recurring bi-weekly mentorship sessions. — assignee: Priya, due: 2026-07-15, depends on: None  
  > Yes, I will send that calendar invite to Dave by next Wednesday.

**Gaps**
- [low] Potential schedule delay due to uncoordinated DevOps availability during their upcoming infrastructure upgrade. — _Alex highlights that the DevOps team might face resource constraints next month, but proactive alignment is deferred until after the design document is completed._

**Questions**
- `lookup` What service is being migrated to PostgreSQL?  
  answer: The core billing service.  
  > We need someone to own the PostgreSQL migration for the core billing service.
- `lookup` Who will Priya be meeting with for career mentorship sessions?  
  answer: Dave.  
  > I was planning to set up bi-weekly mentoring sessions with Dave, but I have not scheduled the first one yet.
- `owner` Who is designated as the owner/lead for the database migration project?  
  answer: Priya.  
  > Awesome. So it is settled: Priya will lead the database migration project.
- `date` By what date is the initial draft of the migration architecture document due?  
  answer: July 31, 2026.  
  > Sure thing. I can get the architecture document drafted by the end of the month.
- `multi_hop` What task involving Dave did Priya commit to completing by next Wednesday?  
  answer: Priya committed to sending Dave a calendar invite for recurring bi-weekly mentorship sessions by next Wednesday (July 15, 2026).  
  > I was planning to set up bi-weekly mentoring sessions with Dave, but I have not scheduled the first one yet.  
  > Yes, I will send that calendar invite to Dave by next Wednesday.
- `summary` What were the primary decisions and action items agreed upon during this 1:1?  
  answer: Priya was officially selected to lead the core billing service database migration project. For action items, Priya committed to drafting the migration architecture document by July 31, 2026, and sending Dave a calendar invite for bi-weekly mentorship sessions by July 15, 2026.
- `unanswerable` What is the targeted completion date for the entire database migration into production?  
  answer: None

---

## s04 — Quarterly roadmap prioritisation (text, 1423 words, meeting 2026-07-15)

**Decisions**
- Purchase the third-party analytics integration for $40,000 instead of building a custom analytics platform in-house. — owner: Maya  
  > we will purchase the third-party analytics integration for forty thousand dollars instead of building in-house
- Allocate 25% of total Q3 engineering capacity strictly to technical debt and maintenance. — owner: Liam  
  > allocating twenty-five percent of our total Q3 engineering capacity strictly to technical debt and maintenance
- Freeze all non-essential feature development for the mobile app during Q3. — owner: Maya  
  > freeze all non-essential feature development for the mobile app during Q3

**Action items**
- Deliver high-fidelity mockups for the automated onboarding flow. — assignee: the design team, due: 2026-07-24, depends on: None  
  > deliver the high-fidelity mockups for the automated onboarding flow by July twenty-fourth
- Draft and share the revised budget breakdown for the vendor contract. — assignee: Fiona, due: 2026-07-20, depends on: None  
  > draft and share the revised budget breakdown for the vendor contract by July twentieth
- Compile and present a detailed report on billing support ticket categories. — assignee: Sam, due: 2026-07-31, depends on: None  
  > compile and present a detailed report on the billing support ticket categories by July thirty-first
- Complete technical security assessment for the analytics vendor. — assignee: Liam, due: 2026-08-07, depends on: compliance team signs off  
  > complete the technical security assessment for the analytics vendor by August seventh

**Gaps**
- [high] Unresolved conflict between sales and engineering over the Salesforce two-way sync deadline, threatening a $500,000 deal with Apex Corp. — _Derek stated Apex Corp requires the Salesforce sync by August 31st to sign a $500,000 deal, but Liam stated engineering cannot start work until October. The meeting ended without resolving the schedule conflict or establishing a confirmed delivery plan._

**Questions**
- `lookup` What percentage of total Q3 engineering capacity is allocated to technical debt and maintenance?  
  answer: 25%  
  > allocating twenty-five percent of our total Q3 engineering capacity strictly to technical debt and maintenance
- `lookup` How much will the third-party analytics integration cost annually?  
  answer: $40,000  
  > we will purchase the third-party analytics integration for forty thousand dollars instead of building in-house
- `owner` Who owns the decision to dedicate 25% of Q3 engineering capacity to tech debt and maintenance?  
  answer: Liam  
  > allocating twenty-five percent of our total Q3 engineering capacity strictly to technical debt and maintenance
- `date` By what date is the design team required to deliver the high-fidelity mockups for the automated onboarding flow?  
  answer: 2026-07-24  
  > deliver the high-fidelity mockups for the automated onboarding flow by July twenty-fourth
- `multi_hop` Why did the team decide to purchase a third-party analytics solution rather than building a custom in-house engine?  
  answer: Building in-house would cost $120,000 and take six months of engineering time, whereas the third-party integration costs $40,000 and takes much less engineering effort.  
  > building custom analytics in-house will consume one hundred twenty thousand dollars and take six months of core engineering time  
  > we will purchase the third-party analytics integration for forty thousand dollars instead of building in-house
- `summary` What were the key decisions agreed upon during the meeting?  
  answer: The team agreed to buy a third-party analytics integration for $40,000 rather than building in-house, allocate 25% of Q3 engineering capacity to technical debt and maintenance, and freeze non-essential mobile app feature development for Q3.
- `unanswerable` What is the targeted launch date for the enterprise single sign-on feature?  
  answer: None

---

## s05 — Vendor selection call (vtt, 646 words, meeting 2026-07-21)

**Decisions**
- Select DataPulse as the company's analytics vendor due to native Snowflake integration and lower cost. — owner: Marcus  
  > As the product lead, I am deciding that we choose DataPulse as our analytics vendor because of its native Snowflake integration and lower overall cost.

**Action items**
- Submit the DataPulse contract to legal for formal review. — assignee: Priya, due: 2026-07-31, depends on: None  
  > I will submit the DataPulse contract to legal for review by Friday, July 31st.
- Set up the technical pilot for the marketing team. — assignee: Dave, due: 2026-08-03, depends on: None  
  > I will set up the technical pilot for the marketing team starting the week after next.

**Gaps**
- [high] The mandatory EU data residency compliance requirement was brought up but never verified with DataPulse nor assigned to anyone to confirm before making the final vendor decision. — _Priya explicitly stated internal policy requires EU data hosting in Frankfurt or Dublin, but Marcus selected DataPulse without checking compliance or assigning an action item to verify it._

**Questions**
- `lookup` How much did DataPulse quote for their annual subscription?  
  answer: DataPulse quoted forty-five thousand dollars annually for fifty full-access user seats, including standard technical support.  
  > DataPulse came back with a final quote of forty-five thousand dollars annually for fifty full-access user seats, which includes standard technical support.
- `lookup` How much engineering effort would be needed to set up InsightCloud's pipeline?  
  answer: Building and maintaining InsightCloud's custom pipeline would require at least three weeks of dedicated effort from two senior SREs.  
  > I estimated that building, testing, and maintaining that custom pipeline for InsightCloud would consume at least three weeks of dedicated engineering time from two senior SREs.
- `owner` Who made the final decision to select DataPulse as the analytics vendor?  
  answer: Marcus made the final decision to choose DataPulse.  
  > As the product lead, I am deciding that we choose DataPulse as our analytics vendor because of its native Snowflake integration and lower overall cost.
- `date` By what date must Priya submit the DataPulse contract to legal?  
  answer: Priya is scheduled to submit the DataPulse contract to legal by Friday, July 31st, 2026.  
  > I will submit the DataPulse contract to legal for review by Friday, July 31st.
- `multi_hop` Why is DataPulse expected to require less engineering setup effort than InsightCloud?  
  answer: DataPulse provides a native Snowflake integration out of the box requiring less than an hour to set up, whereas InsightCloud requires constructing a custom pipeline that would take two senior SREs three weeks to build and maintain.  
  > DataPulse offers a native integration with Snowflake right out of the box, which means we can connect our data warehouse in less than an hour without writing custom code.  
  > I estimated that building, testing, and maintaining that custom pipeline for InsightCloud would consume at least three weeks of dedicated engineering time from two senior SREs.
- `summary` What were the main outcomes and action items from this vendor selection meeting?  
  answer: Marcus decided to select DataPulse over InsightCloud because of its native Snowflake integration and lower cost. Action items include Priya submitting the contract to legal by July 31st, 2026, and Dave launching the technical pilot for the marketing team starting the week after next (August 3rd, 2026).
- `unanswerable` What specific payment schedule terms did DataPulse request for the contract?  
  answer: None

---

## s06 — All-hands engineering sync (text, 1368 words, meeting 2026-08-04)

**Decisions**
- The engineering team will commit to three-year reserved instances for the main production database cluster. — owner: Marcus  
  > we are going to commit to the three-year reserved instances for the main production database cluster
- CyberShield is selected as the primary auditor for the upcoming SOC2 Type 2 audit. — owner: Elena  
  > we will officially move forward with CyberShield as our primary auditor for the fall cycle
- The launch date for Project Phoenix is delayed until October 15th. — owner: David  
  > we are officially pushing the Project Phoenix launch date back to October 15th
- A standardized pull request template will be adopted across all engineering repositories. — owner: Kevin  
  > we will adopt the standardized pull request template across all engineering repositories

**Action items**
- Audit S3 storage and old buckets to clear out non-compliant data. — assignee: Priya, due: 2026-08-07, depends on: None  
  > Priya, can you take a look at our S3 storage and audit those old buckets by Friday?
- Set up automated cost alerts for the development environment. — assignee: Marcus, due: None, depends on: None  
  > Marcus will set up those automated cost alerts for the dev environment
- Deploy a patch for the legacy authentication service to resolve token format issues. — assignee: Priya, due: 2026-08-05, depends on: None  
  > Priya, you need to get that patch for the legacy auth service deployed by tomorrow
- Prepare VPC network diagrams showing isolation layers for the auditors. — assignee: Kevin, due: 2026-08-10, depends on: Marcus's latest network peering changes  
  > Kevin needs to have those VPC network diagrams ready for the auditors by next Monday
- Update the internal roadmap and notify stakeholders of the new Project Phoenix launch date. — assignee: Chloe, due: 2026-08-07, depends on: None  
  > Chloe, please update the internal roadmap to reflect the new October date by the end of the week
- Draft a new standardized pull request template for review. — assignee: Kevin, due: 2026-08-12, depends on: None  
  > Kevin, please have a draft of that new PR template ready for review by next Wednesday

**Gaps**
- [high] There is no plan for addressing the 200+ bug backlog for Project Phoenix despite the launch delay. — _David mentions a backlog of over 200 bugs and a lack of QA staff due to the hiring freeze. While the launch was delayed, no specific strategy was discussed to clear these bugs with the existing, already stretched-thin development team._
- [medium] Elena is over-allocated across the security audit and infrastructure migration without a designated backup. — _Elena is the owner of the security audit and is also tasked with overseeing the data migration. She explicitly mentions being worried about her workload and needing someone to cover her daily responsibilities, but no one was assigned to help her._

**Questions**
- `lookup` What is the name of the external firm chosen for the security audit?  
  answer: The firm chosen for the security audit is CyberShield.  
  > we will officially move forward with CyberShield as our primary auditor for the fall cycle
- `lookup` How many years is the commitment for the reserved instances?  
  answer: The commitment for the reserved instances is three years.  
  > we are going to commit to the three-year reserved instances for the main production database cluster
- `owner` Who is responsible for the decision to adopt a standardized pull request template?  
  answer: Kevin is the owner of the decision to adopt the standardized pull request template.  
  > I'll be the owner for the rollout
- `date` When is the deadline for Kevin to provide the VPC network diagrams?  
  answer: The deadline for the VPC network diagrams is Monday, August 10, 2026.  
  > Kevin needs to have those VPC network diagrams ready for the auditors by next Monday
- `multi_hop` Why was the Project Phoenix launch date moved from September to October?  
  answer: The launch was delayed because a hiring freeze prevented the team from hiring three necessary QA engineers, leaving the team with a 200+ bug backlog and insufficient testing coverage for a September launch.  
  > the hiring freeze for all non-critical roles is staying in place through the end of the year  
  > We're just not going to have the coverage  
  > we are officially pushing the Project Phoenix launch date back to October 15th
- `summary` What were the key outcomes regarding infrastructure and security?  
  answer: The team decided to move the production database to a three-year reserved instance plan to save costs and will implement automated cost alerts. For security, they selected CyberShield as their SOC2 auditor, assigned Kevin to prepare network diagrams, and tasked Marcus with migrating legacy data to encrypted volumes.
- `unanswerable` What is the specific dollar amount of the budget surplus from the previous quarter?  
  answer: None

---

## s07 — Design critique (text, 679 words, meeting 2026-08-12)

**Decisions**
- Remove the optional phone number field from the second onboarding screen. — owner: Rachel  
  > we are removing the optional phone number field from screen two completely

**Action items**
- Update the Figma component library with the revised spacing guidelines. — assignee: None, due: 2026-08-21, depends on: None  
  > Someone needs to update the Figma component library with the revised spacing guidelines by next Friday.

**Gaps**
- [high] Accessibility review for WCAG compliance was flagged as necessary before launch but was left unscheduled without an assigned owner. — _Sarah noted that WCAG accessibility compliance is required prior to public launch, and Rachel acknowledged low-contrast text issues on screens three and four, but the team postponed assigning an owner or setting a deadline._

**Questions**
- `lookup` How many topic chips are currently in the grid on screen three?  
  answer: There are sixteen topic chips laid out in a grid on screen three.  
  > We have sixteen topic chips laid out in a grid.
- `lookup` What call-to-action button color did Leo suggest using?  
  answer: Leo suggested using bright green for the call-to-action buttons.  
  > I used primary blue for the Next buttons across all screens, but Leo suggested using bright green for contrast.
- `owner` Who made the final call to remove the optional phone number field from screen two?  
  answer: Rachel made the final decision to remove the optional phone number field.  
  > As PM, I'm making the final call: we are removing the optional phone number field from screen two completely.
- `date` What is the deadline for updating the Figma component library with the revised spacing guidelines?  
  answer: The deadline is August 21, 2026.  
  > Someone needs to update the Figma component library with the revised spacing guidelines by next Friday.
- `multi_hop` Why does Sarah think SMS notification toggles on screen four will be problematic after Rachel's decision?  
  answer: Rachel decided to remove the optional phone number field from screen two, which means SMS notifications on screen four will not make sense without collecting a phone number first.  
  > As PM, I'm making the final call: we are removing the optional phone number field from screen two completely.  
  > If we removed phone number from screen two, then SMS notifications on screen four do not make sense unless they add a phone number here.
- `summary` What were the main outcomes and action items from the onboarding design critique?  
  answer: The team made one decision to remove the optional phone number field from screen two, while postponing decisions on button colors, step counts, and walkthrough formats. Additionally, an unassigned action item was noted to update the Figma component library spacing guidelines by August 21, 2026.
- `unanswerable` What color was ultimately decided for the primary call-to-action buttons?  
  answer: None

---

## s08 — Customer escalation review (vtt, 1428 words, meeting 2026-08-19)

**Decisions**
- Proceed with a dedicated hotfix for the timeout issue by increasing memory limits and extending load balancer timeouts for the customer's environment. — owner: Marcus  
  > We will move forward with the dedicated hotfix for the timeout issue
- Approve a fifteen percent service credit for the customer's next billing cycle. — owner: Sarah  
  > I'm officially approving a fifteen percent credit for their next billing cycle.

**Action items**
- Draft a formal incident report for the customer. — assignee: Elena, due: 2026-08-20, depends on: None  
  > I'll get that draft incident report to you by this Thursday.
- Run the full regression suite on the hotfix build. — assignee: Elena, due: None, depends on: Marcus finishing the hotfix build and deploying it to the staging environment.  
  > I'll run the full regression suite once the hotfix build is ready.
- Update the internal escalation dashboard with the new timelines. — assignee: David, due: None, depends on: None  
  > I will update the internal escalation dashboard with these new timelines

**Gaps**
- [high] The promised delivery date for the hotfix (Friday, Aug 21) is earlier than the engineering team's realistic deployment estimate (Tuesday, Aug 25). — _Sarah explicitly told the customer the fix would be ready by Friday, but Marcus stated that engineering needs until the following Tuesday to safely deploy, creating a high risk of customer dissatisfaction and potential churn when the deadline is missed._

**Questions**
- `lookup` What is the row limit where the CSV export starts failing for Global Dynamics?  
  answer: The CSV export begins to time out on datasets that exceed 50,000 rows.  
  > The CSV export is timing out because the worker nodes are hitting memory limits on datasets over 50,000 rows.
- `lookup` Which customer is threatening to churn?  
  answer: Global Dynamics is the customer threatening to cancel their contract.  
  > their CTO has threatened to cancel their contract entirely if we don't resolve the data export issues immediately.
- `owner` Who is the owner of the goodwill credit decision?  
  answer: Sarah is the owner of the decision to issue the credit.  
  > I'm officially approving a fifteen percent credit for their next billing cycle.
- `date` What is the deadline for Elena to provide the draft incident report?  
  answer: The draft incident report is due on Thursday, August 20th, 2026.  
  > I'll get that draft incident report to you by this Thursday.
- `multi_hop` Why is Elena's regression testing dependent on Marcus's work?  
  answer: Elena cannot perform the regression testing until Marcus completes the hotfix build and makes it available in the staging environment.  
  > I'll run the full regression suite once the hotfix build is ready.  
  > I'll get it to staging as fast as I can, but realistically, I won't have the build ready for you until late tomorrow night or Friday morning.
- `summary` What are the key resolutions from the meeting regarding the Global Dynamics escalation?  
  answer: The team decided to implement a temporary hotfix involving increased memory limits (owned by Marcus) and approved a 15% billing credit (owned by Sarah). Elena will draft an incident report and perform testing once the build is ready, while David will update the internal escalation dashboard.
- `unanswerable` How many total users does Global Dynamics have on their enterprise plan?  
  answer: None

---

## s09 — Hiring committee debrief (text, 1140 words, meeting 2026-09-01)

**Decisions**
- The committee will extend a job offer to Alex Rivera for the Senior Backend Engineer position. — owner: Sarah  
  > I will take ownership of the final decision to hire Alex Rivera

**Action items**
- Complete reference checks for Alex Rivera. — assignee: Marcus, due: 2026-09-04, depends on: None  
  > have them wrapped up by Friday, September 4th
- Obtain approval from the finance department for Alex Rivera's higher salary package. — assignee: David, due: None, depends on: None  
  > clear the compensation package with the finance department

**Gaps**
- [medium] Jamie Chen's lack of experience with real-time streaming and Kafka was noted as a concern but never fully addressed or resolved. — _Elena explicitly raised a concern about Jamie's technical fit for the company's future architecture, but the conversation was quickly diverted to Alex, leaving Jamie's status as a potential backup or future hire ambiguous._

**Questions**
- `lookup` What concern did David raise regarding Alex's candidacy?  
  answer: Alex's salary expectations are approximately twenty percent higher than the company's initial budget for the role.  
  > asking for a base that is about twenty percent higher than our initial budget
- `lookup` What specific technology did Elena mention Jamie lacked experience with?  
  answer: Jamie lacked experience with Kafka and real-time streaming technologies.  
  > worried about Jamie's lack of experience with Kafka or any real-time streaming
- `owner` Who is the owner of the decision to hire Alex?  
  answer: Sarah is the owner of the decision to hire Alex Rivera.  
  > I will take ownership of the final decision to hire Alex Rivera
- `date` By what date must the reference checks for Alex be completed?  
  answer: The reference checks must be completed by Friday, September 4, 2026.  
  > have them wrapped up by Friday, September 4th
- `multi_hop` Why did the team decide to move forward with Alex despite the budget concerns raised by David?  
  answer: The team chose Alex because their system design performance was exceptional and their seniority is considered critical for the upcoming infrastructure migration in Q4.  
  > Alex's performance on the system design portion was honestly the best I have seen  
  > we really need that level of seniority for the infrastructure migration
- `summary` What were the main outcomes of the hiring committee debrief?  
  answer: The committee decided to offer the Senior Backend Engineer position to Alex Rivera, a decision owned by Sarah. Marcus is responsible for completing Alex's reference checks by September 4th, and David will seek budget approval from the finance team for Alex's higher salary requirements. Jamie Chen was passed over due to a lack of experience with real-time streaming technologies.
- `unanswerable` What was the specific score Alex received on the take-home coding assignment?  
  answer: None

---

## s10 — Platform migration working session (text, 1847 words, meeting 2026-09-09)

**Decisions**
- Use gRPC for all internal service-to-service calls to keep latency low. — owner: Marcus  
  > I'm officially deciding we go with gRPC for all internal service-to-service calls to keep latency low.
- Adopt a database-per-service strategy to ensure services are truly decoupled. — owner: Elena  
  > I'll take ownership of the database-per-service strategy to ensure we don't have cross-service joins.
- Use Kong as the API Gateway due to its extensive plugin ecosystem. — owner: David  
  > I'm making the call to use Kong as our API Gateway because of its plugin ecosystem.
- Implement OAuth2 using Keycloak for identity management. — owner: Priya  
  > We'll implement OAuth2 using Keycloak for our identity management, and I'll own that piece.
- Use Kafka for asynchronous event-driven updates across the platform. — owner: Sarah  
  > I'll own the decision to use Kafka for our event-driven updates across the platform.

**Action items**
- Draft the gRPC proto definitions for the User service. — assignee: Marcus, due: 2026-09-18, depends on: None  
  > I'll also have the gRPC proto definitions for the User service drafted by next Friday.
- Set up the initial Kong configuration in the staging environment. — assignee: David, due: 2026-09-30, depends on: None  
  > I can set up the initial Kong configuration in staging by the end of the month, so September 30th.
- Prepare a benchmark report for Keycloak performance. — assignee: Priya, due: 2026-09-15, depends on: None  
  > I'll have a benchmark report for Keycloak performance ready by September 15th.
- Provision the RDS instances for the new microservices. — assignee: Elena, due: 2026-09-25, depends on: None  
  > I'll provision the RDS instances for the new microservices by September 25th.
- Write the Kafka producer logic for the Order service. — assignee: Sarah, due: 2026-10-02, depends on: Configuration of the Confluent Schema Registry  
  > if Elena finishes the Schema Registry on the 28th, I'll write the Kafka producer logic for the Order service by October 2nd.
- Configure the Confluent Schema Registry. — assignee: Elena, due: 2026-09-28, depends on: None  
  > I'll also configure the Confluent Schema Registry first, I'll do that by September 28th.
- Audit the legacy monolith for hardcoded SQL queries. — assignee: Marcus, due: 2026-09-20, depends on: None  
  > I'm going to audit the legacy monolith for hardcoded SQL queries by September 20th.

**Gaps**
- [high] Missing formal rollback or revert plan for the data migration process. — _Marcus suggests simply 'starting over' if the migration fails, which Elena notes lacks a revert path if bugs are found post-migration._
- [medium] The CommonUtils shared library has no assigned owner for its required rewrite. — _Priya and Marcus both decline ownership due to workload, and Sarah tables the issue without a resolution, risking service build delays._

**Questions**
- `lookup` Which tool was selected for identity management?  
  answer: Keycloak was selected for identity management.  
  > We'll implement OAuth2 using Keycloak for our identity management, and I'll own that piece.
- `lookup` What is the due date for the Keycloak performance benchmark report?  
  answer: The report is due on September 15th, 2026.  
  > I'll have a benchmark report for Keycloak performance ready by September 15th.
- `owner` Who is the designated owner for the decision to adopt a database-per-service architecture?  
  answer: Elena is the owner of the database-per-service strategy.  
  > I'll take ownership of the database-per-service strategy to ensure we don't have cross-service joins.
- `date` What is the deadline for Marcus to finish auditing the legacy monolith for hardcoded SQL queries?  
  answer: The deadline is September 20th, 2026.  
  > I'm going to audit the legacy monolith for hardcoded SQL queries by September 20th.
- `multi_hop` Why can't Sarah finish the Order service Kafka producer logic before the end of September?  
  answer: Sarah's task is due on October 2nd because it depends on Elena completing the Confluent Schema Registry configuration, which is scheduled for September 28th.  
  > I'll also configure the Confluent Schema Registry first, I'll do that by September 28th.  
  > if Elena finishes the Schema Registry on the 28th, I'll write the Kafka producer logic for the Order service by October 2nd.
- `summary` What are the primary architectural components and owners decided upon for the new platform?  
  answer: The team decided on gRPC for internal communication (Marcus), a database-per-service model (Elena), Kong as the API Gateway (David), Keycloak for identity management (Priya), and Kafka for event-driven updates (Sarah).
- `unanswerable` What is the specific version of the PostgreSQL database we are migrating to?  
  answer: None

---
