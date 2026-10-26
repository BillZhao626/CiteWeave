"""Literal source equation/definition groups; no question or semantic judgment."""

import ast
import re

from citeweave.navigation_units import complete_arithmetic_assignment

DEFINITION = re.compile(r"^\s*[-•◦▪]\s+([A-Za-z_][A-Za-z0-9_]*)\s+is\b")


def source_expression_groups(parent, groups, atoms):
    flat = [e for g in groups for e in g]
    if flat != list(parent.content_ids) or len(set(flat)) != len(flat):
        raise ValueError("expression_complete_parent_membership")
    if any(e not in atoms for e in flat):
        raise ValueError("expression_missing_source_atom")
    if len({str(atoms[e].version_id) for e in flat}) > 1:
        raise ValueError("expression_cross_version")
    if parent.confidence != "VERIFIED_RULE":
        return groups, []

    def text(g):
        return "\n".join(atoms[e].text for e in g)

    out: list[list[str]] = []
    proofs: list[dict] = []
    i = 0
    while i < len(groups):
        expression = text(groups[i])
        if (
            i < 1
            or not out
            or not text(out[-1]).rstrip().endswith(":")
            or not complete_arithmetic_assignment(expression)
            or i + 2 >= len(groups)
            or text(groups[i + 1]).strip().casefold() != "where:"
        ):
            out.append(list(groups[i]))
            i += 1
            continue
        tree = ast.parse(" ".join(expression.split())).body[0]
        if not isinstance(tree, ast.Assign):
            raise ValueError("expression_assignment_boundary")
        called_nodes = {
            id(n.func)
            for n in ast.walk(tree.value)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        }
        variables = {
            n.id for n in ast.walk(tree.value) if isinstance(n, ast.Name) and id(n) not in called_nodes
        }
        names, definition_groups = [], []
        j = i + 2
        while j < len(groups):
            match = DEFINITION.match(text(groups[j]))
            if not match:
                break
            names.append(match[1])
            definition_groups.append(list(groups[j]))
            j += 1
        # The complete, adjacent where-list must define every literal free
        # variable once. Ambiguous/missing definitions leave old groups intact.
        if not variables or len(set(names)) != len(names) or set(names) != variables:
            out.append(list(groups[i]))
            i += 1
            continue
        introduction = out.pop()
        equation_group = introduction + list(groups[i])
        definitions = list(groups[i + 1]) + [e for g in definition_groups for e in g]
        out.extend([equation_group, definitions])
        proofs.append(
            dict(
                expression_ids=list(groups[i]),
                introduction_ids=introduction,
                equation_group=equation_group,
                definition_group=definitions,
                variables=sorted(variables),
                definition_names=names,
                binding="LITERAL_CONTIGUOUS_PUBLISHED_GROUPS_NOT_SEMANTIC_CERTIFICATION",
            )
        )
        i = j
    if [e for g in out for e in g] != flat:
        raise ValueError("expression_original_order_changed")
    return out, proofs
