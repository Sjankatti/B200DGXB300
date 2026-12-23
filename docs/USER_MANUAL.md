# User manual

For students, faculty, research scholars and developers.

## 1. Sign in

Open the AI Factory address given by your administrator. Sign in with your university email, or choose **Create account** if self-registration is on (new accounts are Students). The top-right corner shows your name and role.

| Role | Can |
|---|---|
| Student | create projects, upload datasets, train within a small GPU quota (10 GPU hours, 1 job at a time by default) |
| Research Scholar | the same with a larger quota (100 h, 2 jobs) |
| Faculty | the same with 200 h and 4 jobs, and can see the user list |
| Developer | 50 h, 2 jobs, and can create API keys |
| Factory Admin / Super Admin | everything, including users, quotas and the audit log |

Your quotas and usage are on **My account & API keys**.

## 2. Projects

Everything you make belongs to a project. **Projects → New project**. Add classmates or co-researchers with **Add member** (by email) as viewer, editor or owner. Viewers can look; editors can upload and train; owners can also add members and delete the project.

## 3. Datasets

**Dataset Management → Upload a dataset.** Pick the project and task, then the file.

| Task | Upload |
|---|---|
| Tabular classification / regression | CSV, TSV, Excel (.xlsx/.xls), JSON or JSONL with one row per example. Set the target column (the thing to predict). |
| Image classification | ZIP with one folder per class: `cats/001.jpg`, `dogs/002.png`, … |
| Text classification | CSV with a text column and a label column (set the label as the target). A ZIP of .txt files is stored and previewed, but training needs the CSV form. |
| Audio classification | ZIP with one folder of .wav/.mp3/.flac per class (stored and previewed now; training arrives in a later phase) |

Open a dataset to see:

- **Statistics**: rows or files, classes, missing values per column, duplicates, unreadable images, mean/min/max and most frequent values.
- **Preview**: the first 50 rows with missing cells highlighted, or thumbnails per class, or audio players.
- **Clean** (tables): remove duplicates, drop or fill missing values, drop columns. This makes a **new version**; the original stays.
- **Split**: train / validation / test fractions, stratified so every class keeps its share. Without a saved split, training uses 70/15/15.

Tip: if a column is computed from the target (for example `final_score` when predicting `result` pass/fail), drop it, otherwise the model "cheats" and scores 100%.

## 4. Train a model

From a dataset page choose **Train a model**, or go to **Model Training**.

1. Dataset and version.
2. Architecture. Tabular: logistic/linear regression, random forest, gradient boosting, SVM (scikit-learn, CPU, seconds) or MLP (PyTorch). Images: Simple CNN, ResNet-18/50, VGG-11, Inception v3, EfficientNet-B0, ViT-B/16, plus any custom model your admin installed. Text: TF-IDF + logistic regression, LSTM, GRU, Transformer, BERT.
3. Compute: a GPU (its current load is shown) or CPU.
4. Hyperparameters for PyTorch models: epochs, batch size, learning rate, optimiser (Adam, AdamW, SGD, RMSprop), loss, image size, start from ImageNet weights, early stopping patience, checkpoint interval.
5. **Start training.**

Good first settings: Simple CNN, 10–20 epochs, batch 32, learning rate 0.001, image size 64–128. ResNet-18 with ImageNet weights usually reaches high accuracy on small image sets in a few epochs.

The job waits in the queue if the GPU you chose is busy or you are already running your maximum number of jobs.

## 5. Read the results

The job page refreshes every 3 seconds:

- Accuracy, precision, recall and F1 (macro averages) for classification; R², MAE and RMSE for regression, measured on the test split.
- Training and validation loss per epoch; validation metrics per epoch.
- Confusion matrix: rows are the true class, columns the predicted class; the diagonal is correct.
- Training time, GPU utilisation and memory per epoch.
- The log, including early stopping and errors.

**Cancel** stops a job within a few seconds. Checkpoints already written stay in storage, but a cancelled job does not register a model.

## 6. Models

Each finished job registers a version under **Model Registry**: accuracy or R², classes, size. **Download** gives a `.pt` (PyTorch) or `.joblib` (scikit-learn) file. ONNX export, TensorRT optimisation and Triton deployment buttons arrive with Phases 2 and 3.

## 7. GPU monitoring and dashboard

**GPU Monitoring** shows each GPU's load, memory, temperature and power, the running jobs and the worker's software versions. **Dashboard** shows platform counters, jobs per day, model scores, your activity and GPU hours by department.

## 8. Use the API

**My account → Create key** (Developers, Faculty and admins). Copy the key; it is shown once. Then:

```bash
KEY=aif_xxxxxxxx
curl -H "X-API-Key: $KEY" https://<server>/api/training
curl -H "X-API-Key: $KEY" -F project_id=1 -F name=iris -F task=tabular_classification \
     -F target_column=species -F file=@iris.csv https://<server>/api/datasets/upload
```

Every endpoint is documented and can be tried at `/api/docs` (**API Playground** in the menu).
