<script setup>
import { computed, reactive, ref } from 'vue'
import { CircleCheck } from 'lucide-vue-next'

const props = defineProps({
    modelValue: { type: Boolean, default: false },
    loading: { type: Boolean, default: false }, // disable buttons while submitting
    success: { type: Boolean, default: false } // show success message after submit
});

const emit = defineEmits(["update:modelValue", "submit", "update:success"]);

const categories = ref(["Agriculture/Agrifood", "Cultural Heritage", "Energy", "Finance", "Geoinformation", "Green Deal/ Circular Economy", "Health", "Language", "Logistics", "Manufacturing/ Industry 4.0", "Media", "Mobility", "Other", "Public Sector", "Security and Law Enforcement", "Skills and Education", "Smart Cities", "Space", "Telecom", "Tourism", "Other"])

const technicalComponents = ref([
    "DSBA",
    "FIWARE",
    "Gaia-X",
    "IDSA/IDS",
    "Phontus-x",
    "Other"
]);

const isOpen = computed({
    get: () => props.modelValue,
    set: (v) => emit("update:modelValue", v)
});

const successModel = computed({
  get: () => props.success,
  set: (v) => emit("update:success", v),
});

const form = reactive({
    url: "",
    name: "",
    category: "",
    sponsor: "",
    description: "",
    contactEmail: "",
    technicalComponents: ""
});

const errors = reactive({
    url: "",
    name: "",
    sponsor: "",
    category: "",
    description: "",
    technicalComponents: "",
    contactEmail: ""
});

function resetErrors() {
    errors.url = "";
    errors.name = "";
    errors.sponsor = "";
    errors.contactEmail = "";
    errors.technicalComponents = "";
    errors.category = "";
    errors.description = "";
}

function isValidUrl(value) {
    try {
        const u = new URL(value);
        return u.protocol === "http:" || u.protocol === "https:";
    } catch {
        return false;
    }
}

function validate() {
    resetErrors();

    if (!form.url.trim()) errors.url = "The URL is required.";
    else if (!isValidUrl(form.url.trim())) errors.url = "Please enter a valid URL (https://...).";

    if (!form.name.trim()) errors.name = "The data space name is required.";

    if (!form.sponsor.trim()) errors.sponsor = "The sponsor is required.";

    if (!form.technicalComponents.length) errors.technicalComponents = "At least one technical component is required.";

    if (form.contactEmail.trim().length == 0) errors.contactEmail = "The contact email is required.";

    if (form.category.length == 0) errors.category = "At least one category is required.";

    if (form.technicalComponents.length == 0) errors.technicalComponents = "At least one technical component is required.";

    if (!form.description.trim()) errors.description = "The description is required.";

    return !errors.url && !errors.name && !errors.contactEmail && !errors.sponsor && !errors.technicalComponents && !errors.category && !errors.description;
}


function close() {
    // clean form
    form.url = "";
    form.name = "";
    form.sponsor = "";
    form.contactEmail = "";
    form.technicalComponents = "";
    form.category = "";
    form.description = "";
    successModel.value = false;
    isOpen.value = false;  
}

function onSubmit() {
    if (!validate()) return;

    const payload = {
        url: form.url.trim(),
        name: form.name.trim(),
        sponsor: form.sponsor.trim(),
        technicalComponents: form.technicalComponents,
        category: form.category,
        description: form.description.trim(),
        contactEmail: form.contactEmail.trim(),
    };

    emit("submit", payload);
}
</script>

<template>
    <Teleport to="body">
        <Transition enter-active-class="transition-opacity duration-150 ease-out" enter-from-class="opacity-0"
            enter-to-class="opacity-100" leave-active-class="transition-opacity duration-150 ease-in"
            leave-from-class="opacity-100" leave-to-class="opacity-0">
            <div v-if="isOpen" class="fixed inset-0 z-9999 grid place-items-center bg-black/50 p-4 sm:p-6"
                @click.self="close">
                <Transition enter-active-class="transition duration-150 ease-out"
                    enter-from-class="opacity-0 scale-95 translate-y-1"
                    enter-to-class="opacity-100 scale-100 translate-y-0"
                    leave-active-class="transition duration-150 ease-in"
                    leave-from-class="opacity-100 scale-100 translate-y-0"
                    leave-to-class="opacity-0 scale-95 translate-y-1">
                    <div class="w-full max-w-2xl rounded-2xl bg-white shadow-2xl ring-1 ring-black/10
         max-h-[calc(100vh-2rem)] sm:max-h-[calc(100vh-3rem)]
         overflow-hidden flex flex-col" aria-modal="true" aria-label="Request data space inclusion">
                        <!-- Header -->
                        <div
                            class="flex items-start justify-between gap-4 border-b border-black/10 px-4 py-4 sm:px-6 sm:py-5">
                            <div class="min-w-0">
                                <h2 class="text-base sm:text-lg font-semibold leading-6 text-slate-900">
                                    Request data space inclusion
                                </h2>
                                <p class="mt-1 text-sm text-slate-600">
                                    Add your data space to our search service for data space catalogs. We’ll review your
                                    request and get back to you soon.
                                </p>
                            </div>

                            <button type="button"
                                class="shrink-0 inline-flex h-9 w-9 items-center justify-center rounded-xl text-slate-600 hover:bg-slate-100 hover:text-slate-900 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400 hover:cursor-pointer"
                                aria-label="Close" @click="close">
                                <span class="text-xl leading-none">×</span>
                            </button>
                        </div>

                        <!-- Scrollable content area -->
                        <div class="flex-1 min-h-0 overflow-y-auto">
                            <!-- Body -->
                            <div v-if="!successModel" class="px-4 py-4 sm:px-6 sm:py-5">
                                <div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
                                    <!-- Name -->
                                    <div>
                                        <label class="text-sm font-medium text-slate-800">
                                            Data space name *
                                            <input v-model="form.name" type="text" placeholder="e.g. Catena-X"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                                                :class="errors.name ? 'border-red-300 focus:border-red-400 focus:ring-red-100' : ''" />
                                        </label>
                                        <p v-if="errors.name" class="mt-1 text-xs text-red-600">{{ errors.name }}</p>
                                    </div>

                                    <!-- URL -->
                                    <div>
                                        <label class="text-sm font-medium text-slate-800">
                                            URL *
                                            <input v-model="form.url" type="url" placeholder="https://sample.com"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                                                :class="errors.url ? 'border-red-300 focus:border-red-400 focus:ring-red-100' : ''" />
                                        </label>
                                        <p v-if="errors.url" class="mt-1 text-xs text-red-600">{{ errors.url }}</p>
                                    </div>

                                    <!-- Category -->
                                    <div>
                                        <label class="text-sm font-medium text-slate-800">
                                            Category
                                            <select v-model="form.category"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200">
                                                <option disabled value="" key="">Select category</option>
                                                <option v-for="c in categories" :key="c" :value="c">{{ c }}</option>
                                            </select>
                                        </label>
                                        <p v-if="errors.category" class="mt-1 text-xs text-red-600">{{ errors.category
                                            }}</p>
                                    </div>

                                    <!-- Email -->
                                    <div>
                                        <label class="text-sm font-medium text-slate-800">
                                            Contact email *
                                            <input v-model="form.contactEmail" type="email"
                                                placeholder="sample@email.com"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                                                :class="errors.contactEmail ? 'border-red-300 focus:border-red-400 focus:ring-red-100' : ''" />
                                        </label>
                                        <p v-if="errors.contactEmail" class="mt-1 text-xs text-red-600">{{
                                            errors.contactEmail }}</p>
                                    </div>

                                    <!-- Sponsor -->
                                    <div class="sm:col-span-2">
                                        <label class="text-sm font-medium text-slate-800">
                                            Data Space Authority/Organization *
                                            <input v-model="form.sponsor" type="text"
                                                placeholder="Organization responsible for the data space"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200"
                                                :class="errors.sponsor ? 'border-red-300 focus:border-red-400 focus:ring-red-100' : ''" />
                                        </label>
                                        <p v-if="errors.sponsor" class="mt-1 text-xs text-red-600">{{ errors.sponsor }}
                                        </p>
                                    </div>

                                    <!-- Technical components used -->
                                    <div class="sm:col-span-2">
                                        <label class="text-sm font-medium text-slate-800">
                                            Technology *
                                            <select v-model="form.technicalComponents"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200">
                                                <option disabled value="" key="">Select technical components</option>
                                                <option v-for="tc in technicalComponents" :key="tc" :value="tc">{{ tc }}
                                                </option>
                                            </select>
                                        </label>
                                        <p v-if="errors.technicalComponents" class="mt-1 text-xs text-red-600">{{
                                            errors.technicalComponents }}</p>
                                    </div>

                                    <!-- Description -->
                                    <div class="sm:col-span-2">
                                        <label class="text-sm font-medium text-slate-800">
                                            Description *
                                            <textarea v-model="form.description" rows="3"
                                                placeholder="What does this data space offer? To whom is it directed?"
                                                class="mt-1 w-full rounded-xl border border-slate-200 px-4 py-2.5 text-sm text-slate-900 outline-none focus:border-slate-400 focus:ring-2 focus:ring-slate-200" />
                                        </label>
                                        <p v-if="errors.description" class="mt-1 text-xs text-red-600">{{
                                            errors.description }}</p>
                                    </div>
                                </div>
                            </div>

                            <div v-else class="px-4 py-10 sm:px-6 sm:py-12">
                                <div class="text-center">
                                    <CircleCheck class="mx-auto mb-4 text-green-500" size="48" />
                                    <h3 class="text-lg font-semibold text-slate-900 mb-2">Request sent!</h3>
                                    <p class="text-sm text-slate-700">We have received your request and will review it
                                        shortly.</p>
                                </div>
                            </div>
                        </div>

                        <!-- Footer -->
                        <div v-if="!successModel"
                            class="flex flex-col-reverse gap-3 border-t border-black/10 px-4 py-4 sm:flex-row sm:justify-end sm:px-6 sm:py-5">
                            <button type="button"
                                class="rounded-xl px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-60 hover:cursor-pointer"
                                :disabled="loading" @click="close">
                                Cancel
                            </button>

                            <button type="button"
                                class="rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60 hover:cursor-pointer"
                                :disabled="loading" @click="onSubmit">
                                <span v-if="loading">Sending...</span>
                                <span v-else>Send request</span>
                            </button>
                        </div>
                    </div>
                </Transition>
            </div>
        </Transition>
    </Teleport>
</template>
