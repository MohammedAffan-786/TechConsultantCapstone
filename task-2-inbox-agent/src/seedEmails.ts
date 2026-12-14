import { EmailCategory, EmailRecord } from "./types.js";

interface SeedSpec {
  from: string;
  subject: string;
  body: string;
  category: EmailCategory;
}

const SEEDS: SeedSpec[] = [
  // 1-12: how_to
  { from: "sarah@localdental.com", subject: "How do I connect Stripe to accept member payments?", body: "We just launched our directory and want to take recurring monthly payments via Stripe. Where are the API keys entered?", category: "how_to" },
  { from: "mike@fitnesshub.org", subject: "Social media links in General Settings", body: "Where do I update our Instagram and LinkedIn URLs so they appear in the site footer?", category: "how_to" },
  { from: "elena@petcarepro.net", subject: "Import member categories via CSV", body: "We have 200 pet service categories in a spreadsheet. Can we bulk import them via CSV instead of typing one by one?", category: "how_to" },
  { from: "david@lawlink.co", subject: "Can we send a mass email campaign to members?", body: "We want to send a monthly newsletter to all 800 active members. Is there a built-in mass email tool?", category: "how_to" },
  { from: "nina@weddingpros.io", subject: "Setting up email forwarders for our domain", body: "How do I forward info@weddingpros.io to my personal Gmail inside the admin panel?", category: "how_to" },
  { from: "tom@homefixers.com", subject: "How to change member profile URL structure", body: "We want member URLs to show city and category for SEO. Which setting controls URL permalinks?", category: "how_to" },
  { from: "claire@artguild.org", subject: "Approve new members manually before listing goes live", body: "Right now new signups appear immediately. How do we require admin approval first?", category: "how_to" },
  { from: "raj@techvendors.in", subject: "Enable Google Maps API for location search", body: "Location autocomplete is showing an error on the search bar. Where do we paste our Google Maps API key?", category: "how_to" },
  { from: "lucy@greenbuilders.co", subject: "Customize the header logo size", body: "Our logo looks tiny on desktop. Where in Design Settings can we adjust logo dimensions?", category: "how_to" },
  { from: "omar@tutorconnect.edu", subject: "Allow members to upload PDF brochures", body: "Tutors want to attach a syllabus PDF to their profile. Is there a post type or add-on for PDFs?", category: "how_to" },
  { from: "hannah@foodiemap.com", subject: "Hide phone numbers from non-logged-in visitors", body: "We only want registered users to see business phone numbers. How do we gate that field?", category: "how_to" },
  { from: "ben@autoexperts.net", subject: "Export all active leads to Excel", body: "Where do I download a CSV of all lead inquiries submitted this quarter?", category: "how_to" },

  // 13-22: new_project
  { from: "greg@austinrealtors.com", subject: "New project: Real estate agent directory with MLS feed", body: "We want to launch a directory for 1,500 Austin realtors and sync listings from our MLS feed. Can we schedule a kickoff?", category: "new_project" },
  { from: "sophia@medspaguide.com", subject: "Redesign our homepage and search filters", body: "Our current directory looks dated. We want a modern hero section, faster search, and custom membership tiers.", category: "new_project" },
  { from: "carlos@latamb2b.com", subject: "Migrate 4,000 listings from WordPress to Brilliant Directories", body: "We are currently on GeoDirectory in WordPress and want to migrate all listings, reviews, and images cleanly.", category: "new_project" },
  { from: "laura@ecofranchise.org", subject: "Multi-city franchise directory build", body: "We need separate landing pages for 25 US cities with localized SEO and a shared member database.", category: "new_project" },
  { from: "kevin@boatbrokers.com", subject: "Custom Zapier + HubSpot CRM integration", body: "Every time a high-value lead comes in, we want it pushed to HubSpot with deal stage tracking.", category: "new_project" },
  { from: "amara@wellnesscollective.co", subject: "Launch a paid practitioner marketplace", body: "We need booking links, verified badges, and tiered annual subscriptions for holistic therapists.", category: "new_project" },
  { from: "peter@industrialparts.biz", subject: "B2B supplier portal with RFQ workflow", body: "Buyers should be able to request quotes from up to 5 suppliers at once and compare responses.", category: "new_project" },
  { from: "maya@yogaretreats.org", subject: "Bilingual English/Spanish directory setup", body: "Can we build a bilingual site where users toggle between English and Spanish seamlessly?", category: "new_project" },
  { from: "daniel@vetnetwork.com", subject: "Mobile-first redesign for emergency vet finder", body: "80% of our traffic is mobile. We need instant geolocation and click-to-call cards.", category: "new_project" },
  { from: "rachel@craftbeertrail.com", subject: "Interactive brewery map and passport check-in", body: "We want visitors to filter breweries by dog-friendly patio and track visits.", category: "new_project" },

  // 23-30: refund
  { from: "karen@boutiquefinds.com", subject: "Requesting a refund for annual renewal", body: "My card was charged $299 yesterday for annual renewal, but we closed our business last month. Please refund.", category: "refund" },
  { from: "steve@plumbingpros.net", subject: "Charged twice for the VIP Lead Add-on", body: "I see two identical $49 charges on my statement from Oct 10. Can you refund the duplicate charge?", category: "refund" },
  { from: "diana@solocoach.co", subject: "Cancel subscription and refund unused month", body: "I signed up 3 days ago and realized this isn't the right fit. Do you offer a 14-day refund?", category: "refund" },
  { from: "frank@rooferdirect.com", subject: "Refund for custom CSS hours not used", body: "We prepaid for a 10-hour retainer and only used 4 hours before pausing. Can the remaining 6 hours be refunded?", category: "refund" },
  { from: "jenny@craftyhome.org", subject: "Accidental upgrade to Enterprise tier", body: "I clicked upgrade by mistake while testing billing settings. Please revert and refund the difference.", category: "refund" },
  { from: "paul@cityevents.info", subject: "Refund request: add-on didn't work with our theme", body: "We bought the Event Calendar module but it conflicts with our custom header. We'd like a refund.", category: "refund" },
  { from: "monica@healthcoach.io", subject: "Cancel and refund duplicate member invoice", body: "Our client was billed twice due to a browser refresh. Please issue a refund for invoice #4481.", category: "refund" },
  { from: "alan@truckingjobs.com", subject: "Money back request after 24 hours", body: "Just purchased yesterday and our board decided to pause the project. Requesting full refund.", category: "refund" },

  // 31-38: complaint
  { from: "victor@fastlocksmiths.com", subject: "Site search is painfully slow and broken!", body: "Since yesterday's update, searching by zip code takes 12 seconds and returns zero results. Customers are leaving!", category: "complaint" },
  { from: "brenda@seniorcarehub.org", subject: "Unacceptable downtime during our ad campaign", body: "We spent $1,500 on Google Ads today and the signup page was returning a 500 error all morning.", category: "complaint" },
  { from: "jason@autorepairusa.com", subject: "Spam bots flooding our contact forms", body: "We received 400 fake Russian spam leads overnight. Why isn't reCAPTCHA blocking these?", category: "complaint" },
  { from: "tina@bridaldirectory.com", subject: "Member images disappeared after CSV import", body: "Your import tool wiped out 150 profile photos! This is a disaster—please fix immediately.", category: "complaint" },
  { from: "eric@solarinstallers.co", subject: "Still waiting 5 days for a simple DNS fix", body: "Nobody replied to my ticket from Monday. Our SSL certificate is still showing invalid.", category: "complaint" },
  { from: "linda@musicteachers.net", subject: "Billing portal keeps declining valid cards", body: "Three members called us today saying Stripe declined their valid Visa cards. Fix this ASAP.", category: "complaint" },
  { from: "sam@greenlawns.biz", subject: "Mobile menu overlaps the search button", body: "On iPhone Safari, nobody can tap the search button because the sticky header covers it.", category: "complaint" },
  { from: "olivia@chicagoeats.com", subject: "Newsletter emails landing in spam folder", body: "Our members aren't getting welcome emails or password resets. Your mail server reputation seems broken.", category: "complaint" },

  // 39-46: quote
  { from: "nathan@legalmatchups.com", subject: "Quote for custom attorney verification badge workflow", body: "How much would it cost to build an automated bar-number check and verified badge on attorney profiles?", category: "quote" },
  { from: "chloe@designersguild.co", subject: "Pricing for migrating 1,200 listings + custom theme", body: "Can you send an estimate for migrating our Airtable directory and styling a clean portfolio grid?", category: "quote" },
  { from: "marcus@logisticspro.io", subject: "How much for a custom API sync with Salesforce?", body: "We need two-way sync between member records and Salesforce accounts. What's the ballpark cost and timeline?", category: "quote" },
  { from: "priya@ayurvedadir.com", subject: "Estimate for multi-currency Stripe checkout", body: "We serve US, UK, and India. What would it cost to support USD, GBP, and INR pricing?", category: "quote" },
  { from: "george@constructionbid.net", subject: "Quote for speed optimization and Core Web Vitals", body: "Our Lighthouse mobile score is 38. How much to get it above 85?", category: "quote" },
  { from: "amber@tutoringhub.org", subject: "Cost for custom parent-tutor messaging inbox", body: "We want an on-site chat inbox instead of email forwarding. Please share a rough quote.", category: "quote" },
  { from: "ryan@fitnessretreats.com", subject: "Pricing for ongoing monthly maintenance retainer", body: "Do you offer a $200/month plan for small changes, updates, and priority support?", category: "quote" },
  { from: "kim@petgroomers.co", subject: "Estimate to add SMS lead notifications via Twilio", body: "Groomers want instant text alerts when a customer requests a quote. How many hours is that?", category: "quote" },

  // 47-54: follow_up
  { from: "alex@dentalfinder.com", subject: "Following up on our Stripe webhook fix from Tuesday", body: "Hi team, just checking if the webhook retry patch was deployed to production yet?", category: "follow_up" },
  { from: "meghan@homeinspect.org", subject: "Any update on the CSV import mapping?", body: "We sent our sample spreadsheet last Thursday—when can we test the staging import?", category: "follow_up" },
  { from: "brandon@boatrentals.co", subject: "Status of Milestone 2 homepage redesign", body: "We approved the Figma mockups 4 days ago. How is the homepage build progressing?", category: "follow_up" },
  { from: "vanessa@weddingvenues.com", subject: "Checking in on our SSL & custom domain setup", body: "We updated the CNAME records yesterday morning. Has propagation completed on your end?", category: "follow_up" },
  { from: "trevor@cleanenergy.io", subject: "Follow-up: Quote we discussed on Monday's call", body: "Did you get a chance to finalize the hour breakdown for the map filter upgrade?", category: "follow_up" },
  { from: "natalie@localchefs.net", subject: "Update on refund ticket #8821", body: "It's been 3 business days since you approved my refund. When should it hit our bank?", category: "follow_up" },
  { from: "derek@fitnessclubs.org", subject: "Re: Mobile header CSS tweak", body: "I cleared cache as suggested, and it's fixed on Android, but iOS still clips. Any update?", category: "follow_up" },
  { from: "grace@eldercare.com", subject: "Following up on custom search filter proposal", body: "Our board meets tomorrow—can you send the updated proposal before 5 PM?", category: "follow_up" },
];

export function buildSeedEmails(): EmailRecord[] {
  return SEEDS.map((s, idx) => ({
    id: `seed-${String(idx + 1).padStart(3, "0")}`,
    from: s.from,
    subject: s.subject,
    body: s.body,
    receivedAt: new Date(Date.now() - (SEEDS.length - idx) * 3600_000).toISOString(),
    category: s.category,
    status: "pending",
    aiDraft: "",
    finalReply: "",
    citations: [],
    confidence: 0,
    modelUsed: "",
    costUsd: 0,
    latencyMs: 0,
    promptVersion: 1,
  }));
}
