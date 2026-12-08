"""The demo engine.

An in-process provider that needs no server, no GPU and no network. It returns
schema-valid answers for every engine task so the whole product can be built
and demoed offline. A few concepts (velocity, Newton's second law, units,
skull, cranium) have hand-written content; every other concept gets clearly
labelled generic content.

Select it with BASICS_PROVIDER=mock."""

import json
import re
from collections import Counter

from app.engine.providers.base import LLMRequest, ProviderError


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


STOPWORDS = {
    "about", "above", "after", "also", "because", "before", "between", "called",
    "consists", "contains", "during", "every", "found", "from", "have", "into",
    "made", "more", "other", "over", "part", "parts", "should", "since", "some",
    "than", "that", "their", "them", "then", "there", "these", "they", "this",
    "those", "through", "under", "very", "which", "while", "with", "within",
    "would", "where", "calculate", "student", "question",
}


# ------------------------------------------------------------------
# Hand-written knowledge for the demo concepts
# ------------------------------------------------------------------

KB = {
    "velocity": dict(
        define=(
            "Velocity is the rate at which an object's position changes in a "
            "particular direction. It is a vector, so it has a size (speed) and a "
            "direction. It is found by dividing the displacement by the time taken."
        ),
        how=(
            "Take the change in position, which is the displacement, and divide it "
            "by the elapsed time: v = d / t. More displacement in the same time, or "
            "the same displacement in less time, gives a larger velocity."
        ),
        props=["Equals displacement divided by time", "Measured in metres per second (m/s)", "Has direction as well as size"],
        parts=[("Displacement", "the change in position that forms the top of the ratio"), ("Time interval", "the duration that forms the bottom of the ratio")],
        meaning="Velocity tells you how quickly, and in which direction, position is changing.",
        rels=[
            ("Displacement", "is divided to give velocity", "Velocity is built from displacement, so changing displacement changes velocity directly."),
            ("Time", "is the divisor", "A longer time for the same displacement lowers the velocity."),
            ("Acceleration", "is the rate of change of velocity", "Acceleration describes how velocity itself changes over time."),
        ],
        inside=[("A distance and time question", "Velocity links the two given numbers into one meaningful result.")],
        outside=[("Road traffic", "Journey times and speed limits depend on velocity."), ("Weather", "Wind velocity decides how fast and where a storm moves.")],
        core="In the car question, 100 m is the displacement and 20 s is the time, so the velocity is 100 m divided by 20 s, which is 5 m/s.",
        manip=[
            ("Cycling", "A rider covers more or less distance per minute to change pace.", "Arrival time can be planned."),
            ("Aviation", "Pilots change speed and heading together.", "The aircraft reaches a target point on schedule."),
        ],
        system=(
            "A delivery van drives a straight road between two towns while a tracker logs "
            "its position every minute and a dashboard shows the van's speed to the dispatcher."
        ),
        components=["Position log (distance covered)", "Clock (time elapsed)", "Calculation that relates the two", "Dashboard display"],
        role="Velocity is the calculation that turns logged positions and times into one usable rate.",
        absence="Without velocity the tracker would show positions and times but no rate, so arrival times could not be predicted.",
        scenario=(
            "A courier app logs a scooter covering 150 m in 30 s. After a software update "
            "the app combines the two logged numbers in a new way and shows the result as the scooter's speed."
        ),
        removed=["dividing displacement by time"],
        result="The dashboard claims the scooter is travelling at 4500 m/s, faster than a jet.",
        question="Find what was removed from the speed calculation, explain how its absence produced the dashboard figure, and show with numbers how restoring it fixes the readout.",
        fix="Restore the relation v = displacement / time: 150 m / 30 s = 5 m/s.",
        proofs=["Units check: metres divided by seconds gives m/s, which is a speed, while metres times seconds is not.", "Sense check: 5 m/s is a brisk scooter pace, while 4500 m/s is physically impossible."],
        details=["Identify displacement as 150 m and time as 30 s.", "Apply v = d / t."],
        rubric=[
            ("Says the calculation must divide displacement by time instead of combining them another way", 3),
            ("Restores the relation with the logged numbers: 150 m / 30 s = 5 m/s", 3),
            ("Supports the fix with a units check or a sense check", 2),
            ("Explains why 4500 m/s is impossible or misleading", 1),
        ],
    ),
    "newton's second law": dict(
        define=(
            "Newton's second law states that the acceleration of an object is directly "
            "proportional to the net force acting on it and inversely proportional to its mass. "
            "In symbols, F = m a, where force is measured in newtons."
        ),
        how=(
            "Multiply the object's mass by its acceleration to find the net force, or rearrange "
            "the relation to find acceleration as force divided by mass. A bigger force gives a "
            "bigger acceleration, and a bigger mass gives a smaller one."
        ),
        props=["Force equals mass times acceleration", "Force is measured in newtons (N)", "Acceleration points in the direction of the net force"],
        parts=[("Net force", "the combined push or pull acting on the object"), ("Mass", "how much matter resists a change in motion")],
        meaning="The net force on an object decides how quickly its motion changes, and mass decides how strongly it resists.",
        rels=[
            ("Mass", "is multiplied by acceleration", "Heavier objects need more force for the same acceleration."),
            ("Acceleration", "results from net force", "Acceleration is the visible effect of an unbalanced force."),
            ("Newton's first law", "is the special case of zero net force", "When the net force is zero the acceleration is zero."),
        ],
        inside=[("A force calculation", "The law links the given mass and acceleration to one force value.")],
        outside=[("Vehicle braking", "Stopping force depends on the car's mass and how fast it must slow."), ("Rocket launch", "Thrust must exceed weight by enough to give the needed acceleration.")],
        core="In the 5 kg question, mass 5 kg times acceleration 2 m/s2 gives a force of 10 N.",
        manip=[
            ("Sports", "A coach has athletes push harder or reduce load to change acceleration.", "Sprint starts get faster."),
            ("Shipping", "Cargo is loaded or unloaded to change a vehicle's mass.", "The same engine force gives a different acceleration."),
        ],
        system=(
            "A warehouse robot pushes loaded carts along a corridor; its controller picks the "
            "motor force from the cart's mass and the acceleration the schedule requires."
        ),
        components=["Cart (mass)", "Motor (force)", "Schedule (required acceleration)", "Controller that links the three"],
        role="The law is the rule the controller uses to choose the right motor force.",
        absence="Without the law the controller would guess the force, so carts would stall when heavy or jerk when light.",
        scenario=(
            "A warehouse robot has a mass of 5 kg and its schedule asks for an acceleration of 2 m/s2. "
            "After a software update the motor controller combines these two numbers in a new way to choose the motor force."
        ),
        removed=["multiplying mass by acceleration"],
        result="The controller reports a force of 7 units, so the loaded robot stalls on the ramp.",
        question="Identify what was removed from the force calculation, explain how its absence caused the stall, and prove how restoring it fixes the robot.",
        fix="Restore F = m a: 5 kg x 2 m/s2 = 10 N of motor force.",
        proofs=["Units check: kg times m/s2 gives newtons, while kg plus m/s2 has no meaning.", "Numbers check: 10 N is more than the 7 units reported, so the robot was under-powered."],
        details=["Mass is 5 kg and acceleration is 2 m/s2.", "Force is the product of the two."],
        rubric=[
            ("Says force must be found by multiplying mass by acceleration, not adding them", 3),
            ("Restores the calculation: 5 kg x 2 m/s2 = 10 N", 3),
            ("Supports the fix with a units check", 2),
        ],
    ),
    "units": dict(
        define=(
            "Units are the agreed standards used to measure a quantity, such as metres for length "
            "or newtons for force. A number without its unit does not say what was measured or how much."
        ),
        how=(
            "Every measured value is written as a number together with a unit, and only values with "
            "compatible units can be added or compared. Calculations also combine units, so m divided by s gives m/s."
        ),
        props=["A number plus a unit is a measurement", "Only like units can be added", "Units combine when quantities are multiplied or divided"],
        parts=[("SI base units", "the standard set that all other units are built from")],
        meaning="Units say what a number measures, so they keep calculations meaningful.",
        rels=[
            ("Quantity", "is measured in a unit", "Each physical quantity has a matching unit."),
            ("Calculation", "must keep units consistent", "Mixing incompatible units gives meaningless results."),
        ],
        inside=[("A worked solution", "Checking units catches wrong formulas early.")],
        outside=[("Cooking", "Recipes fail when grams and kilograms are confused."), ("Engineering", "Unit mix-ups have destroyed real spacecraft.")],
        core="In the force question, kg times m/s2 must give newtons, so the final answer needs the unit N.",
        manip=[("Medicine", "Doses are converted between mg and g.", "Patients receive a safe amount."), ("Shipping", "Weights are converted between kg and tonnes.", "Loads are priced and packed correctly.")],
        system="A bakery orders ingredients through a sheet where every quantity is written with a unit and the supplier converts between kilograms and grams automatically.",
        components=["Quantity column", "Unit column", "Converter", "Supplier order"],
        role="Units tell the converter and the supplier what each number means.",
        absence="Without units the supplier cannot tell 2 kilograms from 2 grams, so orders are wrong.",
        scenario=(
            "A bakery's order sheet lists flour as 2 and sugar as 500 after a spreadsheet error wiped the labels. "
            "A new baker adds the two numbers and places the order."
        ),
        removed=["unit labels"],
        result="The bakery receives 502 bags of ingredients and has nowhere to store them.",
        question="Work out what was removed from the sheet, explain how its absence caused the order, and show how restoring it fixes the order.",
        fix="Restore the units: flour 2 kg and sugar 500 g, which are different quantities that cannot simply be added.",
        proofs=["2 kg equals 2000 g, so adding 2 and 500 mixes incompatible amounts.", "Restoring labels shows the real order is 2 kg of flour and 500 g of sugar."],
        details=["Convert to a common unit before comparing.", "Keep a unit with every number."],
        rubric=[
            ("Says the missing unit labels caused the mix-up", 3),
            ("Shows that the two numbers are in different units and cannot be added", 3),
            ("Restores the correct order with units", 2),
        ],
    ),
    "skull": dict(
        define=(
            "The skull is the group of bones that forms the framework of the head. It is built "
            "from cranial bones that surround the brain and facial bones that shape the face, "
            "and it also holds the openings for sight, smell, breathing and eating."
        ),
        how=(
            "The cranial bones form a rigid shell around the brain, while the facial bones frame the eyes, nose and mouth. "
            "Joints called sutures lock the cranial bones together, and only the lower jaw moves."
        ),
        props=["Rigid protective shell for the brain", "Made of cranial and facial bones", "Only the mandible is movable"],
        parts=[("Cranium", "protects the brain"), ("Facial bones", "shape the face and anchor muscles")],
        meaning="Protection and function share one structure.",
        rels=[
            ("Brain", "is protected by the skull", "The cranial part of the skull absorbs and spreads impact."),
            ("Spine", "joins the skull at its base", "The spinal cord passes through an opening in the skull."),
            ("Facial muscles", "attach to the skull", "Bone gives muscle a fixed place to pull against."),
        ],
        inside=[("The axial skeleton", "The skull is the top of the central skeleton and carries the head's weight on the spine.")],
        outside=[("Safety equipment", "Helmets copy the shell-and-padding idea of the skull."), ("Forensics", "Skull shape helps identify age and injury.")],
        core="In the note the skull is presented as one structure made of two parts that protect and support.",
        manip=[("Helmet design", "Engineers copy curved rigid shells to spread impact.", "Head injuries are reduced."), ("Surgery", "Surgeons open and refit skull bone to reach the brain.", "The brain can be treated and the shell restored.")],
        system="A crash-test lab studies a head model with a rigid outer shell, a padded interior and a few openings for sensors and cables.",
        components=["Rigid shell (cranium)", "Face frame (facial bones)", "Joints between the plates", "Openings for nerves and vessels"],
        role="The skull is the rigid shell and frame that protects the brain and holds the senses in place.",
        absence="Without the skull the brain would sit under soft tissue with no protection and the face would have no frame.",
        scenario=(
            "A crash-test lab builds a dummy head with the brain model sitting directly under the skin and "
            "no hard outer structure. In a gentle 10 km/h bump test the brain model is checked for damage."
        ),
        removed=["rigid bony shell"],
        result="The brain model records severe damage from an impact that a real head would normally survive.",
        question="Name what is missing from the dummy, explain how its absence leads to the damage, and show how adding it fixes the system.",
        fix="Add a rigid, curved shell around the brain model, which is what the skull provides.",
        proofs=["A rigid curved shell spreads an impact over a wide area, lowering the force on any one spot.", "Real heads survive the same bump because the skull shares the load."],
        details=["The shell must enclose the brain.", "It needs openings only where nerves and vessels pass."],
        rubric=[
            ("Says a rigid protective shell around the brain is missing", 3),
            ("Explains that the shell spreads impact force over a wide area", 3),
            ("Says adding the shell fixes the damage and links it to the skull", 2),
        ],
    ),
    "cranium": dict(
        define=(
            "The cranium is the rounded part of the skull that encloses and protects the brain. "
            "It is made of several flat, curved bones that are joined together by fixed joints."
        ),
        how=(
            "Each flat bone curves outward, so an impact is spread across the whole plate and into its neighbours. "
            "Fixed joints called sutures lock the plates into one firm shell."
        ),
        props=["Encloses the brain", "Made of several curved flat bones", "Plates joined by sutures"],
        parts=[("Sutures", "the fixed joints between the plates"), ("Foramen magnum", "the large opening for the spinal cord")],
        meaning="Shape follows protection.",
        rels=[
            ("Skull", "is a part of the skull", "The cranium is the brain-protecting half of the skull."),
            ("Brain", "is protected by the cranium", "The curved plates shield it from impact."),
        ],
        inside=[("The skull", "The cranium forms the roof and back of the head.")],
        outside=[("Architecture", "Domes use the same curved shape to carry loads."), ("Helmets", "Hard hats copy the rounded shell.")],
        core="The note says the cranium encloses and protects the brain.",
        manip=[("Helmet design", "Engineers shape curved plates to spread force.", "Impact is shared across the shell."), ("Infant care", "Soft gaps in babies allow growth until the plates fuse.", "The head can grow and later harden.")],
        system="A hard hat protects a worker by spreading the force of a falling object across its rounded shell and a padded band.",
        components=["Curved outer shell", "Padded band", "Seams between panels"],
        role="The cranium is the curved shell that spreads impact away from the brain.",
        absence="Without a curved shell, any impact would land on one small spot of the brain.",
        scenario=(
            "A toy company makes a head-shaped helmet from one thin flat sheet of plastic. In drop tests the sheet "
            "cracks along a line and the figure inside is damaged."
        ),
        removed=["curved plates joined together"],
        result="The helmet splits at one spot and the figure inside is crushed.",
        question="Work out what design feature is missing, explain how its absence causes the split, and show how adding it fixes the helmet.",
        fix="Use several curved plates joined at fixed seams, as the cranium does.",
        proofs=["Curved shapes spread a load over a wide area, so no single spot carries it all.", "Joined plates share force between neighbours instead of cracking along one line."],
        details=["The plates must curve outward.", "The seams must be fixed and strong."],
        rubric=[
            ("Says the design needs curved plates joined together", 3),
            ("Explains that curvature spreads impact force", 3),
            ("Links the fix to how the cranium protects the brain", 2),
        ],
    ),
}


def _generic(concept: str, subject: str) -> dict:
    topic = subject or "this subject"
    return dict(
        define=(
            f"{concept} is a key element of {topic}. It has a specific meaning, a defined role, and clear "
            "relationships to the other elements in the material. (Demo content: connect a real model for full detail.)"
        ),
        how=f"{concept} works through its relationships with the surrounding elements, and changing it changes what depends on it.",
        props=[f"{concept} has a defined role in {topic}", "It depends on and affects other elements"],
        parts=[],
        meaning=f"{concept} is one working part of a larger system.",
        rels=[("The main concept", "is connected to", f"{concept} supports the main concept of the material.")],
        inside=[(f"The core of {topic}", f"{concept} contributes to how the topic works.")],
        outside=[("Everyday systems", f"Systems outside {topic} can depend on the same idea.")],
        core=f"In this material {concept} is used as part of the main explanation.",
        manip=[("A related system", f"The same idea can be applied or changed in a different {topic} setting.", "The behaviour of the system changes.")],
        system="A small workshop runs a process in which several parts depend on one another and one key element keeps them aligned.",
        components=["Input", "Key element", "Process", "Output"],
        role=f"{concept} keeps the other parts of the process aligned.",
        absence=f"Without {concept} the parts lose alignment and the output becomes unreliable.",
        scenario=(
            "A small workshop runs a process that depends on one key element. That element is quietly "
            "removed without anyone noticing, and the team keeps working as before."
        ),
        removed=[concept],
        result="Within a day the process produces inconsistent output and nobody can explain why.",
        question="Work out what was removed, explain how its absence causes this result, and show with proof how restoring it fixes the system.",
        fix="Restore the missing key element so the parts are aligned again.",
        proofs=["Once the element is restored the output becomes consistent again.", "The inconsistency started exactly when the element was removed."],
        details=["Identify the removed element.", "Explain its role in the process."],
        rubric=[
            ("Identifies the removed element", 3),
            ("Explains how its absence causes the inconsistent output", 3),
            ("Shows with proof that restoring it fixes the system", 2),
        ],
    )


def _entry(concept: str, subject: str) -> dict:
    known = KB.get(concept.strip().lower())
    if known:
        return known

    entry = _generic(concept.strip(), subject)

    # The mastery text must never name the removed element, even when the concept is a
    # common word such as "process". Swap it out of the visible text.
    pattern = re.compile(re.escape(concept.strip()), re.IGNORECASE)
    for key in ("scenario", "result", "question"):
        entry[key] = pattern.sub("the key element", entry[key])

    return entry


# ------------------------------------------------------------------
# Topic maps
# ------------------------------------------------------------------

def _node(nid, name, parent, summary, role, evidence=None, relations=None):
    return {
        "id": nid, "name": name, "parent": parent, "summary": summary,
        "role_in_anchor": role, "evidence": evidence, "relations": relations or [],
    }


def _rel(target, kind, explanation):
    return {"target": target, "kind": kind, "explanation": explanation}


def _skull_map(text: str) -> dict:
    return {
        "topic": "The human skull",
        "anchor": "skull",
        "lineage": ["Skeletal system", "Axial skeleton"],
        "nodes": [
            _node("skull", "Skull", None, "The bony framework of the head.", "The anchor concept of the note.",
                  relations=[_rel("cranium", "has part", "The cranium encloses the brain."), _rel("facial-bones", "has part", "The facial bones frame the face.")]),
            _node("cranium", "Cranium", "skull", "The part that encloses the brain.", "Protects the brain.",
                  relations=[_rel("sutures", "joined by", "Sutures lock the plates together."), _rel("foramen-magnum", "has opening", "The spinal cord passes through it.")]),
            _node("facial-bones", "Facial bones", "skull", "The bones that shape the face.", "Frame the senses and anchor muscles.",
                  relations=[_rel("mandible", "includes", "The lower jaw is a facial bone.")]),
            _node("sutures", "Sutures", "cranium", "Fixed joints between cranial bones.", "Lock the cranium into one shell."),
            _node("foramen-magnum", "Foramen magnum", "cranium", "The large opening at the base of the cranium.", "Lets the spinal cord reach the brain."),
            _node("mandible", "Mandible", "facial-bones", "The lower jaw.", "The only moving bone of the skull."),
        ],
        "highlights": [],
    }


def _velocity_map(text: str) -> dict:
    first = (_sentences(text) or [None])[0]
    return {
        "topic": "Velocity",
        "anchor": "velocity",
        "lineage": ["Physics", "Mechanics", "Kinematics"],
        "nodes": [
            _node("velocity", "Velocity", None, "The rate of change of position with direction.", "What the question tests.",
                  relations=[_rel("displacement", "depends on", "Velocity is displacement over time."), _rel("time", "depends on", "A longer time lowers velocity.")]),
            _node("displacement", "Displacement", "velocity", "The change in position.", "The top of the ratio.", evidence=first),
            _node("time", "Time", "velocity", "The duration of the motion.", "The bottom of the ratio.", evidence=first),
            _node("units", "Units", "velocity", "Metres per second for velocity.", "Must be reported with the answer.",
                  relations=[_rel("velocity", "measures", "The unit says what kind of rate the number is.")]),
        ],
        "highlights": [],
    }


def _force_map(text: str) -> dict:
    first = (_sentences(text) or [None])[0]
    return {
        "topic": "Newton's second law",
        "anchor": "newton-s-second-law",
        "lineage": ["Physics", "Mechanics", "Dynamics"],
        "nodes": [
            _node("newton-s-second-law", "Newton's Second Law", None, "Force equals mass times acceleration.", "What the question tests.",
                  relations=[_rel("mass", "uses", "Mass is multiplied by acceleration."), _rel("acceleration", "uses", "Acceleration is the effect of force.")]),
            _node("mass", "Mass", "newton-s-second-law", "How much matter resists a change in motion.", "A given quantity.", evidence=first),
            _node("acceleration", "Acceleration", "newton-s-second-law", "The rate of change of velocity.", "A given quantity.", evidence=first),
            _node("force", "Force", "newton-s-second-law", "A push or pull measured in newtons.", "The required quantity."),
            _node("units", "Units", "newton-s-second-law", "kg, m/s2 and N.", "The answer must be in newtons."),
        ],
        "highlights": [],
    }


def _generic_map(payload: dict) -> dict:
    text = payload.get("text", "")
    kind = payload.get("kind", "note")
    limit = max(3, min(int(payload.get("max_nodes", 14)), 6))
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]{4,}", text) if w.lower() not in STOPWORDS]
    common = [w for w, _ in Counter(w.lower() for w in words).most_common(limit)]

    title = (payload.get("title") or "").strip()
    anchor_name = payload.get("anchor_hint") or title or (common[0].capitalize() if common else "Main concept")
    anchor_id = _slug(anchor_name) or "main-concept"

    sentences = _sentences(text)
    nodes = [_node(anchor_id, anchor_name, None, f"{anchor_name} is the main concept of the material.", "The anchor concept.")]
    highlights = []

    for word in common:
        if _slug(word) == anchor_id:
            continue
        evidence = next((s for s in sentences if word in s.lower()), None)
        nodes.append(_node(
            _slug(word), word.capitalize(), anchor_id,
            f"{word.capitalize()} appears in the material.",
            f"{word.capitalize()} is one element connected to {anchor_name}.",
            evidence=evidence,
            relations=[_rel(anchor_id, "part of", f"{word.capitalize()} supports {anchor_name}.")],
        ))
        match = re.search(rf"\b{re.escape(word)}\b", text, flags=re.IGNORECASE)
        if match and kind == "note":
            highlights.append({"phrase": match.group(0), "node": _slug(word)})

    return {"topic": anchor_name, "anchor": anchor_id, "lineage": [], "nodes": nodes, "highlights": highlights}


# ------------------------------------------------------------------
# The provider
# ------------------------------------------------------------------

class MockProvider:
    name = "mock"
    model = "basics-mock-1"

    def complete(self, request: LLMRequest) -> str:
        handler = getattr(self, f"_task_{request.task}", None)

        if handler is None:
            raise ProviderError(f"The mock provider has no handler for task {request.task!r}.")

        return json.dumps(handler(request.payload), ensure_ascii=False)

    # ---- exploded view -------------------------------------------------

    def _task_topic_map(self, p: dict) -> dict:
        text = p.get("text", "")
        lowered = text.lower()

        if p.get("kind") == "question":
            if "velocity" in lowered:
                return _velocity_map(text)
            if "force" in lowered:
                return _force_map(text)
            return _generic_map(p)

        if "skull" in lowered:
            data = _skull_map(text)
            for node in data["nodes"]:
                match = re.search(rf"\b{re.escape(node['name'])}\b", text, flags=re.IGNORECASE)
                if match:
                    data["highlights"].append({"phrase": match.group(0), "node": node["id"]})
                evidence = next((s for s in _sentences(text) if node["name"].lower() in s.lower()), None)
                node["evidence"] = evidence
            return data

        return _generic_map(p)

    # ---- stages --------------------------------------------------------

    @staticmethod
    def _in_context(p: dict) -> str:
        concept = p["concept"]
        mode = p.get("mode", "note")

        if mode == "failure":
            failure = p.get("failure") or {}
            return f"The question needs {concept}, and the student's work \"{failure.get('student_work', '')}\" shows it was misapplied."
        if mode == "question":
            return f"{concept} is the concept the whole question tests."

        sentence = next((s for s in _sentences(p.get("context", "")) if concept.lower() in s.lower()), None)
        return sentence or f"The note uses {concept} as part of its main explanation."

    def _task_stage_concept(self, p: dict) -> dict:
        e = _entry(p["concept"], p.get("subject", ""))
        return {
            "definition": e["define"],
            "how_it_works": e["how"],
            "essential_properties": e["props"],
            "parts": [{"name": n, "why": w} for n, w in e["parts"]],
            "in_context": self._in_context(p),
            "check_task": f"In your own words, say what {p['concept']} is and point to where it appears in the {'question' if p.get('mode') != 'note' else 'note'}.",
        }

    def _task_stage_understanding(self, p: dict) -> dict:
        e = _entry(p["concept"], p.get("subject", ""))
        return {
            "key_meaning": e["meaning"],
            "relationships": [{"element": a, "relation": b, "explanation": c} for a, b, c in e["rels"]],
            "effects_inside": [{"system": a, "effect": b} for a, b in e["inside"]],
            "effects_outside": [{"system": a, "effect": b} for a, b in e["outside"]],
            "in_depth": (
                f"{e['meaning']} It connects to the elements around it: "
                + "; ".join(f"{a} {b}" for a, b, _ in e["rels"])
                + ". Inside the topic it shapes the core calculation or structure, and outside the topic the same idea appears in other everyday systems."
            ),
        }

    def _task_stage_implementation(self, p: dict) -> dict:
        e = _entry(p["concept"], p.get("subject", ""))
        return {
            "core_system_use": e["core"],
            "manipulations": [{"system": a, "manipulation": b, "result": c} for a, b, c in e["manip"]],
            "functioning_system": e["system"],
            "system_components": e["components"],
            "concept_role": e["role"],
            "consequence_of_absence": e["absence"],
        }

    def _task_stage_mastery(self, p: dict) -> dict:
        e = _entry(p["concept"], p.get("subject", ""))
        return {
            "scenario": e["scenario"],
            "removed_elements": e["removed"],
            "observed_result": e["result"],
            "question": e["question"],
            "answer_key": {"fix": e["fix"], "proofs": e["proofs"], "details": e["details"]},
            "rubric": [{"criterion": c, "weight": w} for c, w in e["rubric"]],
        }

    def _task_unit_full(self, p: dict) -> dict:
        return {
            "concept_stage": self._task_stage_concept(p),
            "understanding_stage": self._task_stage_understanding(p),
            "implementation_stage": self._task_stage_implementation(p),
            "mastery": self._task_stage_mastery(p),
        }

    # ---- grading -------------------------------------------------------

    def _task_grade_mastery(self, p: dict) -> dict:
        """Rough keyword-overlap grader, good enough to demo the flow.
        A real model replaces this entirely."""

        answer = p.get("answer", "").lower()
        tokens = re.findall(r"[a-z]+|\d+(?:\.\d+)?", answer)
        stems = {t[:5] for t in tokens if t.isalpha()}
        numbers = {t for t in tokens if t[0].isdigit()}
        results = []

        for item in p["rubric"]:
            criterion = item["criterion"].lower()
            keys = {w[:5] for w in re.findall(r"[a-z]{5,}", criterion)}
            keys -= {w[:5] for w in STOPWORDS}
            nums = set(re.findall(r"\d+(?:\.\d+)?", criterion))
            wanted = len(keys) + len(nums)
            hits = [k for k in keys if k in stems] + [n for n in nums if n in numbers]
            met = wanted > 0 and len(hits) / wanted >= 0.4
            results.append({
                "criterion": item["criterion"],
                "met": met,
                "evidence": hits[0] if hits else None,
                "comment": "Covered in the answer." if met else "This point is missing or unclear.",
            })

        met_count = sum(1 for r in results if r["met"])

        return {
            "criteria": results,
            "feedback": f"You covered {met_count} of {len(results)} required points. Review the missing points and try again.",
            "misconceptions": [],
        }

    # ---- reasoning analysis -------------------------------------------

    def _task_diagnose_choices(self, p: dict) -> dict:
        items = []
        for it in p.get("items", []):
            concept = it.get("hint") or " ".join(re.findall(r"[A-Za-z]+", it["question"])[:3]) or "Key idea"
            wrong = not it.get("correct")
            items.append({
                "number": it["number"], "question_concept": concept,
                "misconception": concept if wrong else None,
                "explanation": f"Choosing \"{it['chosen']}\" suggests a mix-up about {concept}." if wrong else None,
            })
        return {"items": items}

    def _task_mark_written(self, p: dict) -> dict:
        answer = p.get("answer", "").lower()
        out = []
        for name, _marks in p.get("criteria", []):
            words = [w for w in re.findall(r"[a-z]{4,}", name.lower())]
            met = bool(words) and any(w in answer for w in words)
            out.append({"criterion": name, "met": met, "evidence": None,
                        "comment": "Shown in the answer." if met else "Not shown in the answer."})
        return {"criteria": out, "feedback": "", "misconceptions": []}

    def _task_analyze_reasoning(self, p: dict) -> dict:
        question = p["question"].lower()
        attempt = p.get("student_attempt") or {}
        steps = [s for s in attempt.get("steps", []) if isinstance(s, dict)]
        number = p.get("question_number", 1)

        if not steps or not attempt.get("attempted", True):
            return {
                "question_number": number, "attempt_status": "not_attempted",
                "first_invalid_step": None, "errors": [],
                "overall_reasoning_assessment": "No reasoning steps were provided.",
                "component_failures": [], "question_concept": None,
            }

        concept = None
        if "velocity" in question:
            concept = ("Velocity", "The question tests the relationship between displacement and time used to find velocity.")
        elif "force" in question and "unit" not in question:
            concept = ("Newton's Second Law", "The question tests the relationship between force, mass and acceleration.")

        analyses = []
        failures = []

        for index, step in enumerate(steps, start=1):
            work = str(step.get("student_work", "")).strip()
            bad = None

            if "velocity" in question and ("\u00d7" in work or "*" in work):
                bad = ("concept", "The student multiplied displacement by time instead of dividing displacement by time.",
                       "Velocity", "The student multiplies distance by time.")
            elif "force" in question and re.search(r"=\s*\w+\s*\+\s*\w+", work):
                bad = ("procedure", "The student added mass and acceleration instead of multiplying them.",
                       "Newton's Second Law", "The student adds mass and acceleration.")

            if bad:
                failures.append(bad[2])
                analyses.append({
                    "step_number": index, "student_work": work, "interpretation": bad[3],
                    "valid": False, "error_type": bad[0], "error_description": bad[1],
                    "concept_involved": bad[2], "confidence": 0.98,
                })
            else:
                analyses.append({
                    "step_number": index, "student_work": work,
                    "interpretation": str(step.get("interpretation", "")) or "The student continues the working.",
                    "valid": True, "error_type": None, "error_description": None,
                    "concept_involved": None, "confidence": 0.9,
                })

        final = str(attempt.get("final_answer") or "").strip()

        if "Newton's Second Law" in failures and final:
            failures.append("Units")
            analyses.append({
                "step_number": len(steps) + 1, "student_work": final,
                "interpretation": "The student reports a force after adding unlike quantities.",
                "valid": False, "error_type": "units",
                "error_description": "The student treats mass and acceleration as directly addable and loses the required units.",
                "concept_involved": "Units", "confidence": 0.95,
            })

        invalid = [a["step_number"] for a in analyses if not a["valid"]]

        return {
            "question_number": number,
            "attempt_status": "attempted",
            "first_invalid_step": min(invalid) if invalid else None,
            "errors": analyses,
            "overall_reasoning_assessment": (
                "The working contains errors." if invalid else "The working is valid."
            ),
            "component_failures": list(dict.fromkeys(failures)),
            "question_concept": (
                {"name": concept[0], "description": concept[1]} if concept else None
            ),
        }
