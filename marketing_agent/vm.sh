# Helper script to manage your GCP VM for MolmoWeb-8B

# 1. Start the VM (Location: northamerica-northeast2-b)
gcloud compute instances start instance-20260527-005715 --zone=northamerica-northeast2-b

# 2. Upload the marketing_agent directory to the VM
# gcloud compute scp --recurse "c:\Users\Rita\Desktop\marketing_agent" instance-20260527-005715:~/marketing_agent --zone=northamerica-northeast2-b

# 3. SSH into the VM
# gcloud compute ssh instance-20260527-005715 --zone=northamerica-northeast2-b