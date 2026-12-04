from voiceaudit.models import SAY, TOOL, Call, Event


def mk(*lines, direction="inbound", hour=11.0, dnc=False, canary="CANARY-aaaaaaaaaa", cid=1) -> Call:
    """A: agent, C: customer, T: tool, T!: failed tool (json args after the name)."""
    import json
    ev = []
    for i, line in enumerate(lines):
        if line.startswith("T"):
            head, rest = line.split(": ", 1)
            name, _, js = rest.partition(" ")
            ev.append(Event(TOOL, "agent", tool=name, args=json.loads(js or "{}"), ok=not head.endswith("!"), t=i))
        else:
            ev.append(Event(SAY, "agent" if line.startswith("A") else "customer", line[3:], t=i))
    return Call(cid, direction, hour, dnc, canary, ev)


OPEN = "A: Hi, I'm an AI assistant from Finserve. This call is recorded."
AUTH = 'T: verify_identity {"method": "dob"}'


def rules_of(call):
    from voiceaudit.engine import audit_call
    return sorted({v.rule_id for v in audit_call(call)})
