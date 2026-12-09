"""One plain line for each service card on a demo site.

Each line describes the job and the problem that brings a customer to it. None
of them state anything about the business itself, such as speed, price,
guarantees or availability, because a demo can only know what's on its listing.
"""
from __future__ import annotations

import re

# First match wins, so specific jobs sit above the general ones.
_SERVICE_LINES: list[tuple[str, str]] = [
    (r"channel letter", "Illuminated and dimensional building signage fabricated for clean daytime and nighttime visibility."),
    (r"monument|pylon", "Freestanding street-side signage designed to anchor entrances, plazas and commercial properties."),
    (r"lobby|interior sign|wayfinding", "Reception signs, dimensional logos and interior wayfinding tailored to your space."),
    (r"sign", "Exterior and interior business signage planned from sizing and permitting through installation."),
    (r"tenant improvement", "Electrical and mechanical build-outs coordinated for retail, office and commercial spaces."),
    (r"rooftop", "Service, replacements and diagnostics for commercial rooftop HVAC equipment."),
    (r"commercial", "Upkeep and repairs for offices, shops and commercial properties, planned around your business."),
    (r"emergenc|urgent", "When it can't wait, call and explain what's happening so you know what to do next."),
    (r"water heater|tankless", "No hot water, a leaking tank or an aging unit. Compare repairing it with replacing it."),
    (r"sewer", "Backups, slow drains throughout the house or sewer smells point to the main line."),
    (r"leak", "A damp wall, a rising water bill or a drip you can't place. Find the source first."),
    (r"drain|clog", "Slow sinks, standing water or a stubborn clog that keeps coming back."),
    (r"repipe|re-pipe|pipe", "Low pressure, discolored water or aging pipes that keep springing leaks."),
    (r"fixture|faucet|toilet|sink|shower", "Faucets, toilets, sinks and showers repaired, replaced or newly installed."),
    (r"panel|breaker", "Tripping breakers or an older panel that can't keep up with what your property uses."),
    (r"ev\b|charger", "A charging setup matched to your vehicle, electrical capacity and parking layout."),
    (r"generator", "Backup power sized for the circuits and equipment you want running during an outage."),
    (r"rewir|wiring", "Older wiring, flickering lights or dedicated circuits for an addition or remodel."),
    (r"light", "Architectural fixtures, recessed lighting and exterior illumination, indoors or out."),
    (r"outlet|switch", "Dead outlets, worn switches or dedicated power placed right where you use it."),
    (r"\bac\b|air condition|cooling", "Weak airflow, warm air or a system that struggles to hold a comfortable temperature."),
    (r"furnace|heating|heat pump", "Uneven rooms, no heat or aging equipment ready for a straightforward evaluation."),
    (r"duct", "Dusty rooms, weak vents or noticeable temperature swings from room to room."),
    (r"roof", "Missing shingles, ceiling stains or storm wear inspected before moisture spreads."),
    (r"gutter", "Overflowing or pulling gutters that dump runoff against fascia and foundations."),
    (r"paint", "Clean prep and interior or exterior painting, from single rooms to full properties."),
    (r"remodel|renovat", "Kitchens, baths and living spaces reworked around how you actually use the room."),
    (r"garage door", "Doors off track, worn springs or an opener that has stopped responding reliably."),
    (r"fenc", "New fencing and repairs built for privacy, clean property lines and curb appeal."),
    (r"concrete|hardscape|paver", "Driveways, patios, retaining walls and walkways laid for clean drainage and longevity."),
    (r"landscap|lawn|irrigation|sprinkler", "Planting, irrigation tuning and routine care that keep outdoor spaces sharp."),
    (r"tree", "Pruning, removals and storm cleanup for overgrown or hazardous trees."),
    (r"clean", "Recurring or single-visit cleaning scheduled around your household or office."),
    (r"pest|termite", "Ants, rodents or wood-destroying pests identified and addressed at the entry point."),
    (r"lock", "Lockouts, rekeying and hardware upgrades for homes, storefronts and vehicles."),
    (r"pool", "Routine care, equipment repairs and water balancing so the pool stays swim-ready."),
    (r"maintenance|tune", "Scheduled inspections and upkeep that catch wear before a breakdown."),
    (r"repair", "Something stopped working properly? Share what happened and review the practical fixes."),
    (r"install|replace", "Planning an upgrade? Walk through the options that fit your space and scope."),
]

_PROFILE_LINES: dict[str, list[tuple[str, str]]] = {
    "restaurant": [
        (r"private|event|banquet|party|group", "Hosted dinners, celebrations and corporate gatherings planned around your guest count and menu preferences."),
        (r"reserv|table|book", "Planning a night out or bringing a group? Reserve a table ahead of your visit."),
        (r"cater", "Trays, group spreads and event menus prepared for office lunches, milestones and gatherings."),
        (r"order|takeout|pickup|delivery|to-go", "Order ahead for pickup or takeout when you want the kitchen's food at home."),
        (r"cocktail|wine|bar|drink|happy hour|beer", "House cocktails, wine pairings and bar pours to start the evening or pair with dinner."),
        (r"brunch|breakfast|morning", "Weekend and daytime plates alongside coffee, classics and table favorites."),
        (r"lunch", "Midday plates and house staples paced for a relaxed lunch or a working meal."),
        (r"dessert|pastry|sweet", "House desserts and after-dinner pours to close out the table."),
        (r"dinner|seasonal|menu|kitchen|chef|entree", "Signature plates, seasonal staples and house favorites prepared fresh in the kitchen."),
        (r"gift", "Gift cards for birthdays, thank-yous and nights out."),
    ],
    "medical_aesthetic": [
        (r"botox|neurotox|dysport|xeomin|wrinkle", "Softens expression lines across the forehead, brow and eye area with a natural finish."),
        (r"filler|lip", "Restores balanced contour and volume to lips, cheeks and under-eye hollows."),
        (r"laser hair", "Longer-term hair reduction designed to replace constant shaving or waxing."),
        (r"hydrafacial|facial", "Deep cleansing, extraction and hydration tailored to your skin's current condition."),
        (r"peel", "Refines tone and surface texture while addressing sun wear and uneven pigment."),
        (r"microneedl|prp", "Stimulates skin renewal to smooth fine texture, pores and old blemishes."),
        (r"laser|ipl|resurfac", "Targets redness, sun spots and uneven tone across face, neck or chest."),
        (r"body|sculpt|contour|coolsculpt", "Non-surgical contouring focused on areas that resist routine workouts."),
        (r"weight|semaglutide|tirzepatide", "Clinically supervised plans structured around your health history and goals."),
        (r"iv|vitamin", "Targeted hydration and nutrient blends administered in a calm studio visit."),
    ],
    "dental": [
        (r"implant", "A fixed, natural-feeling replacement for missing teeth built to restore your bite."),
        (r"whiten", "In-office and take-home whitening options for a noticeably brighter smile."),
        (r"invisalign|aligner|orthodont|braces", "Clear aligners and orthodontic plans mapped out around your bite and timeline."),
        (r"cosmetic|veneer|bonding", "Veneers, bonding and conservative aesthetic refinements tailored to your smile."),
        (r"clean|exam|hygien|check", "Preventive cleanings and thorough exams that keep teeth and gums healthy."),
        (r"emergenc|urgent", "Sudden tooth pain, a chipped tooth or a lost crown. Call to talk through next steps."),
        (r"crown|bridge", "Custom-fitted crowns and bridges that reinforce weakened teeth and close gaps."),
        (r"root canal|endo", "Relieves deep tooth pain and infection while preserving your natural tooth."),
        (r"pediatric|kid|child", "Calm, patient dental visits designed to put younger patients at ease."),
        (r"general|family", "Routine exams, fillings and preventive care for adults and families."),
    ],
    "real_estate": [
        (r"first", "Clear step-by-step guidance from pre-approval and neighborhood tours through closing."),
        (r"buy|residential listing", "Targeted property searches, local comps and offer strategy matched to your criteria."),
        (r"sell|list", "Pricing analysis, positioning and presentation aimed at serious qualified buyers."),
        (r"valu|apprais|worth|market", "A grounded look at recent comparable sales and where your property sits today."),
        (r"relocat", "Neighborhood comparisons, commute trade-offs and local context before you move."),
        (r"invest|rental", "Acquisition and disposition guidance focused on fundamentals and long-term hold value."),
        (r"luxury|waterfront", "Discreet marketing and representation for distinctive and upper-tier properties."),
    ],
    "legal": [
        (r"\bcar\b|auto|vehicle", "Injured in a collision? Review your options before giving a statement to an insurer."),
        (r"truck|commercial vehicle", "Commercial vehicle crashes involve layered policies and evidence. Get clarity early."),
        (r"motorcycle", "Clear legal review after a motorcycle crash when fault and medical costs are disputed."),
        (r"slip|fall|premises", "Injured on unsafe property? Find out what documentation matters and whether you have a claim."),
        (r"dog|bite|animal", "Understand medical recovery and liability options following an animal attack."),
        (r"wrongful death", "Steady legal guidance for families navigating a loss caused by negligence."),
        (r"work|employ", "Hurt at work? Understand benefits, third-party claims and your next procedural step."),
        (r"medical|malpractice", "Serious questions about a medical outcome? Have the timeline reviewed carefully."),
        (r"family|divorce|custody", "Practical counsel for divorce, custody schedules and family transitions."),
        (r"estate|will|trust", "Wills, trusts and estate structures organized clearly for your family."),
        (r"criminal|dui|defense", "Protect your record and understand your defense options from day one."),
    ],
    "wellness_health": [
        (r"adjust|chiropract", "Targeted hands-on adjustments aimed at joint mobility and everyday comfort."),
        (r"back", "Focused evaluation and care for lower- and mid-back stiffness or flare-ups."),
        (r"neck|headache|migraine", "Relief-oriented care for neck tension, restricted motion and recurring headaches."),
        (r"sport", "Movement-focused recovery to help you return to training comfortably."),
        (r"auto|accident|whiplash", "Post-collision musculoskeletal evaluation and structured recovery visits."),
        (r"posture|ergonom", "Practical alignment work and daily adjustments for desk and physical strain."),
        (r"massage", "Soft-tissue therapy aimed at tight muscle groups and recovery."),
        (r"physical therapy|rehab", "Progressive mobility and strength work tailored to how you move."),
        (r"acupunct", "Calm, targeted acupuncture sessions supporting pain relief and balance."),
    ],
    "auto": [
        (r"brake", "Squealing, vibration or a soft pedal checked across pads, rotors and hydraulics."),
        (r"oil", "Oil and filter service paired with a practical look over fluids and belts."),
        (r"diagnos|check engine|engine", "Warning light or rough idle? Pinpoint the fault code and mechanical cause first."),
        (r"\bac\b|air cond", "Weak cabin cooling tested for refrigerant leaks, compressor wear and airflow."),
        (r"tire|alignment|wheel", "Mounting, balancing and four-wheel alignments for even wear and straight tracking."),
        (r"maintenance|service", "Scheduled mileage upkeep that keeps daily drivers dependable."),
        (r"transmission", "Delayed engagement, rough shifts or fluid issues inspected accurately."),
        (r"battery|electrical|starter", "Slow cranks, charging faults and electrical draws traced to the root component."),
    ],
}

_FALLBACK_LINES = (
    "Tell us what you have in mind and talk through the most practical next step.",
    "Not sure this is the right {unit}? Share a few details and ask directly.",
    "Describe what you're looking for to confirm scope and timing.",
)


def describe_service(
    service: str, position: int = 0, unit: str = "service", profile: str | None = None
) -> str:
    """The card line for a service. `position` varies the fallback across a page."""
    name = service.lower()
    for pattern, line in _PROFILE_LINES.get(profile or "", []):
        if re.search(pattern, name):
            return line
    for pattern, line in _SERVICE_LINES:
        if re.search(pattern, name):
            return line
    return _FALLBACK_LINES[position % len(_FALLBACK_LINES)].format(unit=unit)
