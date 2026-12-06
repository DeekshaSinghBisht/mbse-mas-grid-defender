# Related Work — Draft for Journal Submission

## 1. Quantum Machine Learning for Grid / Cyber-Physical Security

QML has been proposed for anomaly and intrusion detection in cyber-physical systems. Maheshwari et al. [11] evaluated a variational quantum classifier on synthetic datasets but lacked real IoT tests and dynamic identity management. Guo [16] introduced a quantum Local Outlier Factor for IoT anomalies, showing that QML accuracy depends on data quality and depth-aware tuning, with scalability constraints. Grossi et al. [15] built a hybrid QSVM for financial fraud on IBM hardware. Wang et al. [13] integrated SVM with quantum annealing for imbalanced fraud data.

**Gap:** Most QML-for-security work reports optimistic accuracy without honest locked-split evaluation, and none integrates QML with post-quantum cryptography in a safety-critical control loop. Our contribution: a VQC DDoS detector with honest dev/holdout/transfer evaluation, explicitly rejecting quantum-advantage claims, integrated into a MAS safety gate with ML-DSA signatures.

## 2. Post-Quantum Cryptography for Control Systems

PQC (lattice/code-based) secures communication exchange but not anomaly or fraud detection itself [6]. Gharavi et al. [20] surveyed quantum-resistant cryptography for IoT blockchains. Fernandez-Caramés and Fraga-Lamas [20] reviewed PQ blockchain cryptography. However, PQ signatures in safety gates for grid control commands remain underexplored.

**Gap:** We integrate ML-DSA (FIPS 204 Dilithium-44) alongside HMAC in a Rust safety gate, providing hybrid authentication with graceful HMAC-only fallback. This is, to our knowledge, the first PQ signature integration in a grid MAS safety gate.

## 3. Quantum Optimization for Power Systems

QAOA has been applied to power flow, unit commitment, and optimal power flow, but typically on small toy systems without comparison to classical baselines on the same network snapshot. STATCOM dispatch via QAOA is particularly underexplored.

**Gap:** We implement QAOA STATCOM dispatch on the IEEE 33-bus feeder with a classical droop baseline on the same snapshot and disturbance, reporting both costs side by side. No quantum advantage claimed.

## 4. Quantum State Verification and Blockchain Security

QuanFraud [Majumder et al., IEEE TSC 2026] integrates GHZ-θ quantum state verification, DID/AnonCreds identity, and QSVC within an auditable blockchain framework for IoT fraud detection. It achieves a Trust Score of 5.0 but admits QSVC (42% BA) underperforms classical RF/XGBoost (>77% BA). The trade-off is verifiability over accuracy.

**Gap:** We implement GHZ-θ quantum state verification, DID identity binding, and an immutable hash-chained audit log — the same assurance primitives as QuanFraud — but in a grid defense context with a Rust safety gate and ML-DSA. Our local hash chain provides tamper evidence without blockchain; blockchain anchoring is future work.

## 5. Multi-Agent Systems for Grid Defense

MAS architectures for grid protection have been proposed, but few combine perception/decision/actuator separation with fail-closed gating, replay protection, and PQ authentication.

**Gap:** Our MAS perception/decision/actuator split with a journal-backed state machine and persist-before-accept semantics provides a concrete, tested implementation.

## 6. Honest Evaluation in QML Research

A growing body of work criticizes optimistic QML claims due to data leakage, random splits, and barren plateaus [27, 28, 29]. Verma and Simon [27] and Cawley and Talbot [28] document bias in error estimation. Saito and Rehmsmeier [29] show PR curves are more informative than ROC for imbalanced data.

**Contribution:** Our evaluation uses locked dev/holdout/transfer splits with frozen thresholds, bootstrap 95% CIs, and explicit "no quantum advantage" claims — addressing these known pitfalls.

## References (Draft — to be completed)

[11] D. Maheshwari, D. Sierra-Sosa, and B. Garcia-Zapirain, “Variational quantum classifier for binary classification: Real vs synthetic dataset,” IEEE Access, vol. 10, pp. 3705–3715, 2022.
[15] M. Grossi et al., “Mixed quantum–classical method for fraud detection with quantum feature selection,” IEEE Trans. Quantum Eng., vol. 3, 2022.
[16] M. Guo et al., “Quantum algorithm for unsupervised anomaly detection,” Physica A, vol. 625, 2023.
[13] H. Wang et al., “Integrating machine learning algorithms with quantum annealing solvers for online fraud detection,” IEEE Access, vol. 10, 2022.
[20] T. M. Fernandez-Carames and P. Fraga-Lamas, “Towards post-quantum blockchain: A review,” IEEE Access, vol. 8, 2020.
[27] S. Verma and R. Simon, “Bias in error estimation when using cross-validation for model selection,” BMC Bioinf., vol. 7, 2006.
[28] G. C. Cawley and N. L. C. Talbot, “On over-fitting in model selection and subsequent selection bias,” JMLR, vol. 11, 2010.
[29] T. Saito and M. Rehmsmeier, “The precision-recall plot is more informative than the ROC plot,” PLoS One, vol. 10, 2015.
[Majumder2026] S. Majumder et al., “QuanFraud: Quantum State Verification Scheme for Fraud Detection in IoT-Assisted Quantum-Blockchain Networks,” IEEE Trans. Services Comput., vol. 19, no. 1, 2026.
