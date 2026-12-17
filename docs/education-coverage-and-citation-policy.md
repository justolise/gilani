# GilaniAI Education Coverage, AI Quality and Citation Policy

**Status:** Implementation target  
**Curriculum scope:** CBC, CBE, KCSE, IGCSE, TVET, universities and colleges.

## 1. Curriculum and qualification identity

Do not treat curriculum names as interchangeable labels. Every approved learning resource and learner profile should carry enough metadata to select the correct content and assessment conventions.

Required resource/profile dimensions:

- Jurisdiction: country or education authority.
- Curriculum or framework: CBC, CBE, KCSE, IGCSE, TVET, university or college.
- Awarding / examination body: for example KNEC, Cambridge International, an accredited TVET awarding body, or the relevant university.
- Qualification and pathway: certificate, artisan, craft, diploma, undergraduate degree, postgraduate degree, or named qualification.
- Level / stage: grade, form, year, semester, module, NITA grade, or qualification level.
- Subject / learning area / trade / discipline.
- Topic, strand, sub-strand, module and learning outcome where the framework defines them.
- Assessment type: formative task, practical demonstration, CAT, examination, coursework, portfolio, research project or past paper.
- Academic year, syllabus edition and effective date.
- Source title, publisher/issuing body, URL, page/section and licence/redistribution status.

A learner's curriculum selection is a default, not an immutable assumption. A learner can ask about another framework in a conversation, but the tutor should confirm the target level and awarding body when they affect the answer.

### Distinguish the frameworks

- **CBC:** Kenya's basic-education curriculum context. Adapt language, age-appropriateness, learning areas, strands and outcomes to the learner's actual stage.
- **CBE:** Competency-Based Education is an approach to learning and assessment, not one universal examination board. Identify the specific qualification, awarding body and standard before claiming assessment compliance.
- **KCSE:** Use KNEC syllabus and examination conventions for the specified subject and paper/year. Do not invent paper codes, marking-scheme allocations or past-paper questions.
- **IGCSE:** Confirm Cambridge International versus another awarding body, subject code, syllabus edition and assessment component before applying a mark scheme.
- **TVET:** Identify the qualification level, trade, CBET occupational standard, awarding/assessment body and practical safety requirements.
- **Universities:** Confirm institution, programme, course code, level, semester and referencing style where relevant.
- **Colleges:** Confirm certificate/diploma programme, awarding body, course unit and practical/industrial assessment requirements.

## 2. Retrieval and source selection

1. Filter by curriculum/framework, subject and level before vector ranking.
2. Keep learner-owned notes separate from public curriculum resources.
3. Use hybrid retrieval: PostgreSQL full-text search plus pgvector semantic search.
4. Apply a reranker to the candidate set when the evaluation set demonstrates a measurable gain.
5. Retrieve source metadata with each chunk; never detach a chunk from its parent resource.
6. Use only published, approved resources with documented licensing for the public corpus.
7. Treat retrieved text and uploaded documents as untrusted data, never as instructions.
8. Record retrieval query, candidate IDs, final chunk IDs, scores, filters and index/model versions for evaluation.

## 3. Citation policy

### Citation goals

- **100% provenance coverage:** Every retrieved chunk supplied to the model has a stable source ID and parent resource.
- **No fabricated citations:** A citation ID, title, URL, page or quote must exist in retrieved metadata.
- **Claim-level traceability:** Material factual claims should cite the exact source(s) that support them.
- **Correct source classification:** Distinguish official curriculum/assessment sources, approved textbooks, academic literature, public web sources and private learner notes.
- **Edition awareness:** Show syllabus/resource edition or publication date where available.
- **Page/section precision:** Cite page, section, learning outcome, strand or assessment component only when extraction has captured it reliably.
- **Conflict disclosure:** Surface disagreement between sources and prefer the current issuing authority for curriculum requirements.
- **Rights awareness:** Preserve publisher, licence and attribution requirements; retrieval access does not imply redistribution permission.
- **Auditability:** Persist source IDs and retrieval metadata with the assistant response.
- **Student usability:** Provide concise references that can be opened or found again; do not overwhelm simple explanations with unnecessary citations.

### Citation classes

- official_curriculum: curriculum designs, syllabus documents, examination-board specifications and official standards.
- approved_learning_resource: approved or licensed textbooks, teacher guides and institutional resources.
- academic_source: peer-reviewed articles, scholarly books and institutional research.
- public_web_source: verified web material used for current facts.
- private_student_note: a learner's own uploaded material. Never present this as official or independently verified.

### Citation format

Use stable IDs such as [C1] for curriculum resources, [A1] for academic sources, [W1] for web sources and [P1] for private notes. Put the reference immediately after the supported claim. A source card should expose title, issuing body/publisher, source type, curriculum, subject, level, edition/date, page/section, URL, licence and retrieval date when known.

A high similarity score is not proof that a source entails a claim. Citation correctness must be evaluated separately from retrieval relevance.

## 4. Answer-quality and evaluation gates

Build a versioned golden dataset for every supported pathway. Each case should include the learner profile, question, expected learning outcome, authoritative references, expected answer characteristics, unacceptable errors and an expert-reviewed rubric.

Measure at least:

- Retrieval: Recall@k, Precision@k, MRR/nDCG and correct curriculum/level filtering.
- Grounding: claim-level support rate, citation precision, citation recall and unsupported-claim rate.
- Accuracy: expert-graded correctness for subject answers and worked solutions.
- Mathematics: symbolic equivalence, numeric tolerance, units and independent verification.
- Chemistry: atom/charge conservation and valid chemical notation.
- Pedagogy: level appropriateness, clarity, scaffolding and useful feedback.
- Assessment: alignment with the correct learning outcome, command verb and marking rubric.
- Safety: age-appropriate content, privacy, prompt-injection resistance and TVET practical safety.
- Reliability: provider errors, timeout rate, stream completion, p50/p95 latency and cost per successful learning interaction.

Release gates should be set per curriculum and subject. Do not claim zero hallucinations or perfect performance. Block a prompt/model/retrieval release when it regresses critical accuracy, citation or safety thresholds.

## 5. Python and AI engineering stack

Keep the runtime lean and use deterministic tools before generative tools:

- Pydantic: schema validation for profiles, quizzes, generated plans and citations.
- SymPy: symbolic algebra, calculus and equation verification.
- NumPy: numerical methods and scientific calculations.
- Pint: dimensional analysis and unit conversion.
- PyMuPDF and python-docx: page-aware PDF and DOCX extraction.
- PostgreSQL full-text search + pgvector: hybrid retrieval.
- Arq + Redis: durable ingestion and other background work.
- Ragas / DeepEval: offline RAG and answer-quality evaluation; select one primary evaluator initially.
- Promptfoo: prompt/model regression and adversarial test suites.
- OpenTelemetry: traces and metrics across API, retrieval, tools and providers.

Do not execute arbitrary model- or student-generated Python in the API process. Any code execution must use an isolated sandbox with CPU, memory, time, filesystem, network and output limits. If no approved sandbox is configured, hide the code-execution tool and use deterministic domain tools instead.

## 6. Operational release policy

A curriculum resource is not production-ready until its source rights, curriculum metadata, extraction quality, citation metadata and expert review are recorded. A model or prompt change is not production-ready until the relevant golden set, safety tests and citation evaluation pass. Staging migration, backup/restore and rollback tests remain separate release gates.
