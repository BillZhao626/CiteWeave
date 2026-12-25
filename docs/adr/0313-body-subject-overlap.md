# 0313 Distinguish the question's subject from a partial heading match

In a pair of ordinary reports, a question about a particular facility could retrieve opening hours for the building. The generic heading won before the application had checked which passages mentioned the subject. Using the union of adjacent character pairs also allowed intervening words in only one source to suppress the other source.

For ordinary Chinese body matching, retain query bigrams per document. Prefer an unambiguous longer phrase only when every selected document contains it as one continuous string in an eligible paragraph outside the competing heading. A full explicit heading keeps priority. A two-character overlap can still locate material by the old path but cannot replace the subject in this step. Do not join positions or take a vote across files.

A frequency vote overemphasized common attributes. Requiring identical sentences would hide relevant differences. This step uses the existing bounded reading projection. It adds no embedding calls, data transfers or database schema. The additional bigram sets scale with the question and selected version count. A final exact substring check scans at most one extra pass over these documents.

A match is a lexical cue. It does not prove two names denote the same entity, or that historical material is still in force. Unshared or paraphrased names and ties remain limitations. Existing accepted responses retain their own identities and original locators. The change can be reverted independently in `briefing/passages.py`.
